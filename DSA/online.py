# SPDX-License-Identifier: MIT
"""Four-emulator, closed-loop SIL. The only input path is QEMU stdio, never a physical COM port."""

import argparse
import json
import math
import time
from contextlib import ExitStack
from hashlib import sha256

import numpy as np
from blind import export_observation
from docking import ModuleChannels, enumerate_nodes, fixture, start_node
from estimate import anomaly, estimate, reduce_window, static_fit
from experiment import ENVIRONMENTS, profile_for, write_csv
from foam import HOLDOUT, REVERSE
from rig import ENDS, LENGTH, OUT, PERIOD, WINDOW, Rig, Scanner, arrays, request
from wire import Controller, Mode, sample
from world import Instruments, Scenario

MIN_SPACE = 0.36
MAX_TURN = 8.0
MAX_RECOVERY = 15.0
TARGET_MDEG = 3000
MAX_TRAVEL_MM = 550


class Turn:
    """Probe the suggested side. Feedback is solely the last ARM telemetry frame."""

    def __init__(self, kind, side, start, events, recover):
        self.kind = kind
        self.side = side
        self.origin = (start['x_mm'], start['y_mm'])
        self.bias_mdeg = 2000 if kind == 'feedback' and side * start['yaw_mdeg'] < 0 else 1800
        self.events = events
        self.recover = recover
        self.brake = None
        self.done = None
        events.append([LENGTH, {0: 'hold', 1: 'verify_left', -1: 'verify_right'}[side]])

    def command(self, at, board):
        if self.brake is None:
            elapsed = at - LENGTH
            travelled = math.dist(self.origin, (board['x_mm'], board['y_mm']))
            reason = None
            if not self.side:
                reason = 'no_turn'
            elif self.kind != 'feedback' and elapsed >= 2.1 - 1e-7:
                reason = 'fixed_time'
            elif self.kind == 'feedback' and self.side * board['yaw_mdeg'] >= TARGET_MDEG:
                reason = 'heading_reached'
            elif elapsed >= MAX_TURN or travelled >= MAX_TRAVEL_MM:
                reason = 'turn_limit'
            if reason is None:
                # Allow rolling contact to develop. Positive joint bias steers right.
                u = min(1.0, max(0.0, (elapsed - 0.30) / 0.90))
                angle = (
                    2600 if self.kind == 'step' else round(self.bias_mdeg * (1 - math.cos(math.pi * u)) * 0.5)
                )
                return Mode.DRIVE, 80, -self.side * angle, 0
            self.events.append([at, reason])
            self.brake = at
        if at < self.brake + 0.6 - 1e-7:
            return Mode.ARM, 0, 0, 0
        if self.done is None:
            if self.recover:
                if board['mode'] != Mode.RECOVER:
                    self.events.append([at, 'recover'])
                if board['flags'] & 32:
                    self.events.append([at, 'cable_home'])
                elif at >= self.brake + 0.6 + MAX_RECOVERY:
                    self.events.append([at, 'recovery_limit'])
                else:
                    return Mode.RECOVER, 0, 0, 0
            self.done = at
            self.events.append([at, 'off'])
        if at >= self.done + 0.3 - 1e-7:
            return None
        return Mode.OFF, 0, 0, 0


def trial(
    scenario,
    first=1,
    space=0.45,
    output=None,
    turn='feedback',
    *,
    recover=False,
    on_view=None,
    stop=None,
    method='E',
    rig=None,
    navigation=None,
    navigation_seconds=0,
    dock_fixture=None,
    on_inventory=None,
):
    if not np.isfinite(space) or space < 0.10:
        raise ValueError('Invalid scan fixture width')
    if first not in (-1, 1) or turn not in ('step', 'ramp', 'feedback'):
        raise ValueError('Invalid scan order or turn')
    if method not in ('Ew', 'E'):
        raise ValueError('Closed-loop search requires Ew or E')
    profile = profile_for(method, first)
    if dock_fixture is not None and rig is not None:
        raise ValueError('Dock identities must determine the rig layout')
    count = round((LENGTH + MAX_TURN + navigation_seconds + 1 + (MAX_RECOVERY if recover else 0)) / PERIOD)
    sensor = Instruments(scenario.seed, count)
    logs = []
    readings = []
    holds = []
    wind = []
    events = []
    ray = None
    answer = None
    enabled = np.zeros(4, dtype=bool)
    board = None
    turning = None
    ends = [round(t / PERIOD) for t in ENDS]
    wind_samples = [round((t - WINDOW / 2) / PERIOD) for t in ENDS]
    with ExitStack() as stack:
        head=stack.enter_context(Scanner())
        inventory=[]
        if dock_fixture is None:
            p = Rig() if rig is None else rig
            nodes = [head, *(stack.enter_context(Controller()) for _ in range(3))]
        else:
            found=enumerate_nodes([stack.enter_context(start_node(s,uid)) for s,uid in dock_fixture])
            p=Rig(pod_layout=True,stations=[s for s,_,_ in found])
            nodes=[head,*[node for _,_,node in found]]
            # Sensor dynamics/noise are generated in physical module order. Convert
            # to station order only at the bus and geometry boundaries.
            channels=ModuleChannels([c for _,c,_ in found])
            inventory=[{'site':f'B{s:02}','rom':c.uid.hex(),'ppm_gain':c.gain,'ppm_zero':c.zero_counts,
                        'wind_zero_m_s':list(c.wind_zero)} for s,c,_ in found]
            if on_inventory:on_inventory(p.names,inventory)
        start = time.monotonic()
        for k in range(count):
            at = round(k * PERIOD, 4)
            # Interactive sessions run at most in real time and can be stopped
            # on any tick. Batch experiments use the exact same simulation clock.
            if k and stop is not None and stop.wait(max(0, start + at - time.monotonic())):
                events.append([at, 'cancelled'])
                answer = {'side': 0, 'reason': 'cancelled'}
                break
            if k in ends:
                a = arrays(logs[-round(WINDOW / PERIOD) - 1 :])
                holds.append(reduce_window(a['time'], a['xy'], a['ppm'], a['ok'], a['pump'], at, WINDOW))
                if k == ends[0]:
                    skip = (
                        'missing_nodes'
                        if holds[0].good.sum() < 3
                        else 'below_threshold'
                        if not anomaly(holds[0])
                        else 'narrow'
                        if space < MIN_SPACE
                        else None
                    )
                    if skip:
                        answer = {'side': 0, 'reason': skip}
                        events.append([at, skip])
                        break
                    events.append([at, 'start_sweep'])
                elif k == ends[1]:
                    if static_fit(holds[-1]) is None:
                        answer = {'side': 0, 'reason': 'poor_geometry'}
                        events.append([at, 'poor_geometry'])
                        break
                    events.append([at, 'reverse_sweep'])
                elif k == ends[2]:
                    events.append([at, 'repeat_first_pose'])
                else:
                    answer = estimate(method, holds[0], holds[1:], np.array(wind), ray)
                    events.append([at, answer['reason']])
                    events.append([at, 'centre'])
            if at == LENGTH:
                turning = (
                    Turn(turn, answer['side'], board, events, recover)
                    if navigation is None
                    else navigation(p, answer, events)
                )
            cmd = request(at, profile) if turning is None else turning.command(at, board)
            if cmd is None:
                break
            # The environment samples the moving geometry. A synthesized UART
            # line, not a processed ppm value, crosses each MCU boundary.
            ports = p.ports()
            signal, air = scenario.stimulus(ports)
            if inventory:
                counts=channels.encode(sensor.read(k,signal[channels.physical],enabled[channels.physical]),sensor)
            else:
                counts = sensor.read(k, signal, enabled)
            p.co2 = int(counts[0])
            board = nodes[0].request(*cmd, raw=p.raw())
            pod_mode = cmd[0] if cmd[0] in (Mode.OFF, Mode.SAMPLE) else Mode.ARM
            packets = [
                board,
                *[
                    node.request(pod_mode, raw=sample(ppm=int(value)))
                    for node, value in zip(nodes[1:], counts[1:], strict=True)
                ],
            ]
            if any(v['faults'] or v['dropped'] or v['ms'] != (k + 1) * 20 for v in packets):
                raise RuntimeError((at, [(d['ms'], d['dropped'], d['causes']) for d in packets]))
            enabled = np.array([bool(v['flags'] & 4) for v in packets])
            channel_ok=sensor.ok[k,channels.order] if inventory else sensor.ok[k]
            valid = np.array([bool(v['valid'] & 16) for v in packets]) & channel_ok & enabled
            raw_counts=np.array([v['ppm'] or 0 for v in packets])
            ppm=channels.calibrate(raw_counts,sensor) if inventory else raw_counts-sensor.zero
            snap = p.record(board, at, cmd)
            if k in wind_samples:
                if p.wind_offsets is not p.offsets:
                    _, air = scenario.stimulus(p.ports(wind=True))
                err=sensor.wind_error[len(wind)]
                vector=channels.wind(air,err) if inventory else air+err
                wind.append(vector)
                if k == wind_samples[0]:
                    head = snap['links'][0] - snap['links'][1]
                    ray = scenario.camera(ports[0], math.atan2(head[1], head[0]), snap['head_yaw'])
            snap.update(ppm=ppm, ok=valid, steer=cmd[2])
            p.step(board, snap)
            logs.append(snap)
            readings.append(
                dict(
                    time_s=at,
                    command=cmd[0].name,
                    pose=cmd[3],
                    steer_mdeg=cmd[2],
                    b02_x_mm=board['x_mm'],
                    b02_y_mm=board['y_mm'],
                    yaw_mdeg=board['yaw_mdeg'],
                    tension_cn=board['pull_cn'],
                    pwm=board['pwm'],
                    winch=board['winch'],
                    payout_mm=board['payout_mm'],
                    servo_peak_nm=round(snap['servo_peak_nm'], 5),
                    servo_cap_ms=round(snap['servo_cap_s'] * 1000),
                    **{f'{n}_ppm': round(float(ppm[j]), 2) if valid[j] else '' for j, n in enumerate(p.names)},
                    **{f'{n}_valid': int(valid[j]) for j, n in enumerate(p.names)},
                )
            )
            if on_view and k % 5 == 0:
                on_view(logs[-10:], holds, wind, ray, answer, events)
        final = [node.request(Mode.OFF, raw=p.raw() if j == 0 else sample()) for j, node in enumerate(nodes)]
        if any(t['mode'] or t['pwm'] or t['winch'] or t['flags'] or any(t['joints']) for t in final):
            raise RuntimeError('Outputs not neutral')
    log = arrays(logs)
    result = {
        'chamber': scenario.chamber,
        'reference_side': scenario.side if scenario.positive else 0,
        'seed': scenario.seed,
        'first': first,
        'available_space_m': space,
        'emulators': len(nodes),
        'firmware_sha256': [sha256(c.sil_image.read_bytes()).hexdigest() for c in nodes],
        'frames_per_node': len(logs),
        'events': events,
        'estimate': answer,
        'thermal_ray_rad': ray,
        'turn': turn,
        'peak_joint_nm': float(log['servo_peak_nm'].max()),
        'servo_cap_s': round(float(log['servo_cap_s'].sum()), 4),
        'sampled_cap_s': round(float(np.sum(log['effort'] >= 2.99999) * PERIOD), 3),
        'end_reference_heading_deg': float(np.degrees(log['reference_heading'][-1])),
        'end_payout_mm': int(log['roll_mm'][-1]),
        'end_b02_xy_m': log['base'][-1].tolist(),
        'end_heading_deg': float(np.degrees(log['yaw'][-1])),
        'peak_tension_n': float(log['tension'].max()),
        'pump_windows': [s.ppm.round(2).tolist() for s in holds],
        'final_outputs_zero': True,
        'wind_m_s': np.array(wind).tolist(),
    }
    if inventory:
        result['dock_inventory']=inventory
        result['max_fk_error_mm']=float(1000*np.linalg.norm(log['xy']-log['ports'][:,:,:2],axis=-1).max())
    if output:
        output.parent.mkdir(exist_ok=True, parents=True)
        export_observation(holds, wind, ray, output.with_suffix('.sensors.json'),p.names)
        write_csv(output.with_suffix('.csv'), readings)
        output.with_suffix('.json').write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
        np.savez_compressed(output.with_suffix('.npz'), **log)
    return result


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--scene', choices=(*ENVIRONMENTS, *HOLDOUT, *REVERSE), default='cross')
    cli.add_argument('--side', choices=[-1, 1], type=int, default=1)
    cli.add_argument('--first', choices=[-1, 1], type=int, default=1)
    cli.add_argument('--seed', type=int, default=0)
    cli.add_argument('--space', type=float, default=0.45)
    cli.add_argument('--pod-layout', action='store_true', help='Use the separate CAD gas/wind locations at B03, B09 and B13')
    cli.add_argument('--swap-slot',type=int,choices=(3,5),help='Place the movable SIL payload before boot; discover all auxiliary nodes over UART')
    cli.add_argument('--method', choices=('Ew','E'), default='E')
    cli.add_argument('--turn', choices=('step', 'ramp', 'feedback'), default='feedback')
    cli.add_argument(
        '--recover', action='store_true', help='After the turn, exercise B2 cable-based recovery'
    )
    cli.add_argument(
        '--save', default='logs/session', help='Path stem relative to DSA/ for CSV, NPZ and JSON'
    )
    args = cli.parse_args()
    r = trial(
        Scenario(args.scene, args.side, args.seed),
        args.first,
        args.space,
        OUT.parent / args.save,
        args.turn,
        recover=args.recover,
        method=args.method,
        rig=Rig(pod_layout=True) if args.pod_layout and args.swap_slot is None else None,
        dock_fixture=fixture(args.swap_slot) if args.swap_slot is not None else None,
    )
    print('Nodes', r['emulators'], 'frames', r['frames_per_node'], 'events', r['events'])
    print({k: v for k, v in r['estimate'].items() if k != 'profile'})
    print(
        'Heading (deg)',
        r['end_heading_deg'],
        'peak (N m)',
        r['peak_joint_nm'],
        'at cap (s)',
        r['servo_cap_s'],
    )
