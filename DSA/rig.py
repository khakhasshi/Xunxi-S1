# SPDX-License-Identifier: MIT
"""QEMU scan actuation and MuJoCo sensor placement. The solver never receives world coordinates."""

import argparse
import json
import math
import sys
from hashlib import sha256
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'results'
PROFILES = ROOT / 'profiles'
sys.path.insert(0, str(ROOT.parent / 'B2'))
from estimate import NODES
from docking import validate_sites
from plant import PERIOD, Snake
from wire import Controller, Mode

NAMES = NODES
STATIONS = (3, 9, 13)
START = 4.8
ENDS = (10.0, 16.5, 24.0, 31.5)
WINDOW = 1.2
LENGTH = 33.5
PROFILES_TO_BUILD = ('line', 'fixed_left', 'fixed_right', 'aba_left', 'aba_right')


class Scanner(Controller):
    sil_id = 0x12
    sil_image = ROOT / 'firmware/S1_DSA_sil.elf'

    def __init__(self):
        super().__init__()


def request(at, profile):
    if at < 0.6:
        return Mode.OFF, 0, 0, 0
    if at < 1.0:
        return Mode.ARM, 0, 0, 0
    if at < 4.2:
        return Mode.DRIVE, 140, 0, 0
    if at < START:
        return Mode.ARM, 0, 0, 0
    side = 0
    if ENDS[0] <= at < ENDS[-1] and profile != 'line':
        side = 2 if profile.endswith('left') else 3
        if profile.startswith('aba') and ENDS[1] <= at < ENDS[2]:
            side = 5 - side
    return Mode.SAMPLE, 0, 0, side


def fk(origin, yaw, joints, abdominal_port=(0.052, 0.), stations=STATIONS):
    """Local planar forward kinematics from B02 wheel/gyro and joint feedback.

    The first two abdominal links share the horizontal heading of B02 (J02 is pitch).
    Sensor 0 is the G01 grille centre; the other ports lie over their respective cassettes.
    """
    direction = lambda angle: np.array((math.cos(angle), math.sin(angle)))
    nose = origin + 0.156 * direction(yaw) + 0.16142 * direction(yaw - joints[0])
    result = [nose]
    pivot = origin - 0.052 * direction(yaw)
    for j in range(3, 14):
        if j % 3 != 2:
            yaw += joints[j - 1]
        axis = direction(yaw)
        if j in stations:
            right = np.array((axis[1], -axis[0]))
            result.append(pivot - abdominal_port[0] * axis + abdominal_port[1] * right)
        pivot -= 0.104 * axis
    return np.array(result)


class Rig(Snake):
    def __init__(self, model=None, *, pod_layout=False, stations=STATIONS):
        super().__init__(model)
        self.stations=tuple(stations)
        self.names=('H00',*[f'B{j:02}' for j in self.stations])
        validate_sites(self.names)
        self.ids = [self.m.body(k).id for k in self.names]
        self.spine = [self.m.body(f'B{i:02d}').id for i in range(1, 15)] + [self.tail]
        self.offsets = np.array([[-0.16142, 0, -0.016]] + [[0.052, 0, 0.031]] * 3)
        self.wind_offsets = self.offsets
        if pod_layout:
            fit = json.loads((ROOT/'hardware/pod/fit.json').read_text())
            self.offsets[1:] = np.asarray(fit['gas_inlet_mm'])*.001
            self.wind_offsets = self.offsets.copy()
            self.wind_offsets[1:] = np.asarray(fit['wind_center_mm'])*.001

    def ports(self, *, wind=False):
        # Used exclusively by the environment, never as estimator inputs.
        offsets = self.wind_offsets if wind else self.offsets
        points = self.d.xpos[self.ids] + np.einsum(
            'ijk,ik->ij', self.d.xmat[self.ids].reshape(4, 3, 3), offsets
        )
        points[:, :2] -= self.origin
        return points

    def step(self, board, snap):
        reading = self.co2
        self.advance(board)
        self.co2 = reading  # The generic single-probe bench response does not feed this rig.
        snap['servo_peak_nm'] = self.servo_peak_nm
        snap['servo_cap_s'] = self.servo_cap_s

    def record(self, t, at, command):
        measured = np.radians(np.round(np.degrees(self.d.qpos[self.q[:15]]), 1))
        yaw = math.radians(t['yaw_mdeg'] * 0.001)
        origin = np.array([t['x_mm'], t['y_mm']]) * 0.001
        nose = self.d.site('nose').xpos[:2] - self.origin
        fin = self.d.site('fin').xpos[:2] - self.origin
        links = np.vstack((nose, self.d.xpos[self.spine, :2] - self.origin, fin))
        return {
            'time': at,
            'ports': self.ports(),
            'links': links,
            'xy': fk(origin, yaw, measured, self.offsets[1,:2], self.stations),
            'base': origin,
            'yaw': yaw,
            'measured': measured,
            'head_yaw': yaw - measured[0],
            'reference_heading': math.atan2(-self.d.xmat[self.body, 3], -self.d.xmat[self.body, 0]),
            'pump': bool(t['flags'] & 4),
            'wheel': t['speed'],
            'mode': int(t['mode']),
            'pose': command[3],
            'tension': t['pull_cn'] * 0.01,
            'effort': float(np.max(abs(self.d.ctrl[:15]))),
            'tracking_deg': float(np.max(abs(np.degrees(measured) - np.array(t['joints']) * 0.001))),
            'roll_mm': t['payout_mm'],
        }


def arrays(rows):
    return {key: np.asarray([row[key] for row in rows]) for key in rows[0]}


def geometry(log):
    xy = log['ports'][:, :, :2]
    er = np.linalg.norm(xy - log['xy'], axis=-1)
    stats = []
    for end in ENDS:
        sel = (log['time'] >= end - WINDOW) & (log['time'] < end)
        p = xy[sel].mean(axis=0)
        d = p[0] - p[-1]
        span = np.ptp(p @ [-d[1], d[0]]) / np.linalg.norm(d)
        sigma = np.linalg.svd(p - p.mean(axis=0), compute_uv=False)[1]
        stats.append(
            {
                'end_s': end,
                'pump_fraction': float(log['pump'][sel].mean()),
                'weak_axis_mm': round(float(sigma * 1000), 2),
                'span_mm': round(float(span * 1000), 2),
                'max_wheel_mm_s': int(abs(log['wheel'][sel]).max()),
            }
        )
    y = log['links'][:, :, 1]
    travelled = np.linalg.norm(np.diff(log['base'], axis=0), axis=1).sum()
    return {
        'seconds': LENGTH,
        'frames': len(y),
        'approach_m': float(log['base'][round(START / PERIOD), 0]),
        'path_m': float(travelled),
        'max_tension_n': float(log['tension'].max()),
        'peak_command_nm': float(log['servo_peak_nm'].max()),
        'servo_cap_s': round(float(log['servo_cap_s'].sum()), 4),
        'max_fk_error_mm': float(er.max() * 1000),
        'width_m': float(np.ptp(y) + 0.084),
        'windows': stats,
    }


def collect(profile):
    rig = Rig()
    rows = []
    with Scanner() as controller:
        for i in range(round(LENGTH / PERIOD)):
            at = round(i * PERIOD, 4)
            cmd = request(at, profile)
            # Kinematic trials are shared across matched sensor replays. No
            # change in the CO2 number can alter any of these forced policies.
            rig.co2 = 440.0
            t = controller.request(*cmd, raw=rig.raw())
            if t['faults'] or t['dropped']:
                raise RuntimeError(profile, i, t['causes'], t['dropped'])
            rows.append(rig.record(t, at, cmd))
            rig.step(t, rows[-1])
        controller.request(Mode.OFF, raw=rig.raw())
    log = arrays(rows)
    stat = geometry(log)
    if not all(np.isfinite(a).all() for a in log.values()):
        raise ArithmeticError(profile)
    if any(w['pump_fraction'] < 0.90 for w in stat['windows']):
        raise RuntimeError(stat)
    PROFILES.mkdir(exist_ok=True)
    np.savez_compressed(PROFILES / (profile + '.npz'), **log)
    stat['firmware_sha256'] = sha256(Scanner.sil_image.read_bytes()).hexdigest()
    (PROFILES / (profile + '.json')).write_text(json.dumps(stat, indent=2) + '\n')
    print(
        profile,
        'window spans mm:',
        [w['span_mm'] for w in stat['windows']],
        'peak Nm',
        round(stat['peak_command_nm'], 3),
        'max FK error mm',
        round(stat['max_fk_error_mm'], 2),
        flush=True,
    )
    return stat


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('profile', nargs='?', default='all', choices=['all', *PROFILES_TO_BUILD])
    selected = cli.parse_args().profile
    for key in PROFILES_TO_BUILD if selected == 'all' else [selected]:
        collect(key)
