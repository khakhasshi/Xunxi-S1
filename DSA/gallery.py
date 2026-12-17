# SPDX-License-Identifier: MIT
"""Damaged service gallery: survey, approach, repeat the measurement and bring the robot back."""

import argparse
import json
import math
from contextlib import ExitStack
from pathlib import Path

import numpy as np
from estimate import estimate, reduce_window
from experiment import write_csv
from foam import GALLERY_SOLIDS
from model import load
from navigation import ANGLES, ranges
from rig import ENDS, PERIOD, START, WINDOW, Rig, Scanner, arrays, request
from wire import Controller, Mode, sample
from world import Instruments, Scenario

OUT = Path(__file__).parent / 'results/gallery'
OFF = (Mode.OFF, 0, 0, 0)
ARM = (Mode.ARM, 0, 0, 0)


class GallerySource(Scenario):
    @property
    def target(self):
        return np.array([6.0, self.side * 0.48, 0.12])


class GalleryRig(Rig):
    def __init__(self, side, side_feed):
        datum = Rig().origin
        fixtures = [
            (datum[0] + (a + b) / 2, datum[1] + side * (c + d) / 2, (b - a) / 2, (d - c) / 2, h)
            for a, b, c, d, h in GALLERY_SOLIDS
        ]
        fixtures += [(datum[0] + 1.8, datum[1] + s * 0.87, 4.2, 0.03, 0.6) for s in (-1, 1)]
        fixtures.append((datum[0] + 6.03, datum[1], 0.03, 0.84, 0.6))
        super().__init__(load(obstacles=fixtures, mu=0.52))
        self.side = side
        if side_feed:
            # Keep the original 0.40 m initial free span while moving the guide sideways.
            self.fairlead = self.d.site('fin').xpos[:2] + np.array(
                [-math.sqrt(0.4**2 - 0.37**2), side * 0.37]
            )
        self.wrapped_s = 0.0
        self.hit = None
        self.segments = [self.eye, *self.spine]
        self.initial = self.d.xpos[self.segments, :2].copy()
        self.mask = self.m.geom_group == 5

    def tether_span(self, tail_xy):
        # The tail never reaches the second intrusion in this mission. A taut
        # cable can touch the first one's free inner corners. No capstan friction.
        a, b, edge, _, _ = GALLERY_SOLIDS[0]
        x, y = tail_xy - self.origin
        if x <= a:
            return super().tether_span(tail_xy)
        anchor = self.fairlead - self.origin
        slope = (y * self.side - anchor[1] * self.side) / (x - anchor[0])
        end = min(b, x)
        if max(anchor[1] * self.side + (u - anchor[0]) * slope for u in (a, end)) <= edge:
            return super().tether_span(tail_xy)
        pivot = self.fairlead
        prefix = 0.0
        for corner_x, needed in ((a, anchor[1] * self.side > edge), (b, x > b and y * self.side > edge)):
            if needed:
                corner = self.origin + np.array([corner_x, self.side * edge])
                prefix += math.dist(pivot, corner)
                pivot = corner
        last = tail_xy - pivot
        length = max(math.hypot(*last), 1e-7)
        self.wrapped_s += 0.002
        return prefix + length, last / length

    def inspect(self, d):
        if self.hit is None and d.ncon:
            pairs = d.contact.geom
            matches = np.nonzero(self.mask[pairs].any(axis=1))[0]
            if len(matches):
                self.hit = '/'.join(self.m.geom(int(i)).name for i in pairs[matches[0]])

    def advance(self, t):
        super().advance(t, inspect_step=self.inspect)


class Mission:
    def __init__(self, method, seed, side, nodes, side_feed=False):
        self.rig = GalleryRig(side, side_feed)
        self.source = GallerySource('gallery', side, seed)
        self.method = method
        self.nodes = nodes
        self.device = Instruments(seed, 12500)
        self.noise = np.random.default_rng(seed + 4401)
        self.board = None
        self.pump = np.zeros(4, bool)
        self.k = 0
        self.trace = []
        self.answers = []
        self.breadcrumbs = [(0.0, 0.0)]
        self.peak_tension = 0.0
        self.blind_stops = 0
        self.phase = 'enter'

    def tick(self, cmd):
        r = self.rig
        ports = r.ports()
        # Pump dynamics run continuously, even between the two visits.
        excess, air = self.source.stimulus(ports)
        counts = self.device.read(self.k, excess, self.pump)
        r.co2 = int(counts[0])
        board = self.nodes[0].request(*cmd, raw=r.raw())
        mode = cmd[0] if cmd[0] in (Mode.OFF, Mode.SAMPLE) else Mode.ARM
        packets = [
            board,
            *[
                node.request(mode, raw=sample(ppm=int(c)))
                for node, c in zip(self.nodes[1:], counts[1:], strict=True)
            ],
        ]
        self.pump = np.array([bool(v['flags'] & 4) for v in packets])
        snap = r.record(board, self.k * PERIOD, cmd)
        snap['ppm'] = np.array([v['ppm'] or 0 for v in packets]) - self.device.zero
        snap['ok'] = self.pump & self.device.ok[self.k] & np.array([bool(v['valid'] & 16) for v in packets])
        self.board = board
        self.peak_tension = max(self.peak_tension, board['pull_cn'] / 100)
        if self.k % 10 == 0:
            x, y = r.truth()
            tail = r.d.site('fin').xpos[:2] - r.origin
            self.trace.append(
                {
                    'time_s': round(self.k * PERIOD, 2),
                    'phase': self.phase,
                    'x_m': round(float(x), 3),
                    'y_m': round(float(y), 3),
                    'tail_x_m': round(float(tail[0]), 3),
                    'tail_y_m': round(float(tail[1]), 3),
                    'paid_mm': board['payout_mm'],
                    'pull_n': board['pull_cn'] / 100,
                    'steer_mdeg': cmd[2],
                }
            )
        self.k += 1
        if any(v['faults'] or v['dropped'] for v in packets):
            raise InterruptedError('firmware:' + str([v['causes'] for v in packets if v['faults']]))
        r.advance(board)
        if r.hit:
            raise InterruptedError('contact:' + r.hit)
        return snap, air

    def scan(self):
        rows = []
        winds = []
        ray = None
        offsets = [round((t - START) / PERIOD) for t in ENDS]
        mids = [i - round(WINDOW / (2 * PERIOD)) for i in offsets]
        # Independent wind errors on the second visit.
        errors = self.noise.normal(0, 0.0025, (4, 4, 2))
        start = self.k
        for i in range(offsets[-1] + 100):
            snap, wind = self.tick(request(round(START + i * PERIOD, 4), 'aba_left'))
            rows.append(snap)
            if i in mids:
                winds.append(wind + errors[len(winds)])
                if i == mids[0]:
                    head = snap['links'][0] - snap['links'][1]
                    ray = self.source.camera(snap['ports'][0], math.atan2(head[1], head[0]), snap['head_yaw'])
        data = arrays(rows)
        views = [
            reduce_window(
                data['time'], data['xy'], data['ppm'], data['ok'], data['pump'], (start + i) * PERIOD, WINDOW
            )
            for i in offsets
        ]
        result = estimate(self.method, views[0], views[1:], np.asarray(winds), ray, plane_x=6.0)
        self.answers.append(
            {
                'time_s': round(self.k * PERIOD, 2),
                'side': result['side'],
                'reason': result['reason'],
                'median_ppm': round(float(np.median(views[0].ppm[views[0].good])), 1),
                'hint_y_m': result['hint_y_m'],
                'thermal_used': result['thermal_used'],
            }
        )
        return result

    def outbound(self, hint):
        cmd = ARM
        cells = set()
        last_bias = 0
        for i in range(2600):
            xy = np.array([self.board['x_mm'], self.board['y_mm']]) * 0.001
            if xy[0] >= 5.18:
                return
            if i % 5 == 0:
                yaw = math.radians(self.board['yaw_mdeg'] * 0.001)
                j01 = math.radians(round(math.degrees(self.rig.d.qpos[self.rig.q[0]]), 1))
                head = yaw - j01
                origin = (
                    xy
                    + 0.156 * np.array([math.cos(yaw), math.sin(yaw)])
                    + 0.164 * np.array([math.cos(head), math.sin(head)])
                )
                scan = ranges(self.rig)
                lost = self.noise.random(len(scan)) < 0.12
                # Repeatable 0.8 s complete blackout while moving.
                if 8.0 <= i * PERIOD < 8.8:
                    lost[:] = True
                if np.mean(lost) > 0.6:
                    if cmd[0] != Mode.ARM:
                        self.blind_stops += 1
                    cmd = ARM
                    last_bias = 0
                else:
                    ok = (~lost) & (scan < 2.2)
                    distances = scan[ok] + self.noise.normal(0, 0.012, ok.sum())
                    angles = ANGLES[ok] + head
                    points = origin + distances[:, None] * np.column_stack((np.cos(angles), np.sin(angles)))
                    cells.update(map(tuple, np.rint(points / 0.04).astype(int)))
                    cloud = np.asarray(list(cells)).reshape(-1, 2) * 0.04
                    # Find the closest constriction affecting the forward lane.
                    local = cloud[
                        (cloud[:, 0] > xy[0] - 0.32) & (cloud[:, 0] < xy[0] + 2.4) & (abs(cloud[:, 1]) < 0.60)
                    ]
                    target = np.clip(hint or 0.0, -0.13, 0.13)
                    if len(local):
                        face = local[local[:, 0] < local[:, 0].min() + 0.52]
                        if np.median(face[:, 1]) > 0:
                            target = min(target, face[:, 1].min() - 0.145)
                        else:
                            target = max(target, face[:, 1].max() + 0.145)
                    aim = math.atan2(target - xy[1], 0.82)
                    last_bias = round(
                        np.clip(np.clip(-13000 * (aim - yaw), -1700, 1700), last_bias - 145, last_bias + 145)
                    )
                    cmd = (Mode.DRIVE, 140, last_bias, 0)
                    if np.any(distances[abs(ANGLES[ok]) < 0.18] < 0.18):
                        raise InterruptedError('blocked')
                if xy[0] > self.breadcrumbs[-1][0] + 0.08:
                    self.breadcrumbs.append(tuple(xy))
            self.tick(cmd)
        raise InterruptedError('outbound_timeout')

    def withdraw(self):
        self.phase = 'withdraw'
        xs, ys = np.asarray(self.breadcrumbs).T
        bias = 0
        for i in range(4400):
            x, y = self.board['x_mm'] / 1000, self.board['y_mm'] / 1000
            if x <= 0.015 and self.board['payout_mm'] <= 16:
                return
            if x < 0.22:
                cmd = (Mode.RECOVER, 0, 0, 0)
            else:
                yaw = math.radians(self.board['yaw_mdeg'] * 0.001)
                aim = math.atan2(y - np.interp(x - 0.65, xs, ys), 0.65)
                bias = round(np.clip(np.clip(13000 * (aim - yaw), -1600, 1600), bias - 30, bias + 30))
                cmd = (Mode.DRIVE, -95, bias, 0)
            self.tick(cmd)
        raise InterruptedError('return_timeout')

    def run(self):
        status = 'returned'
        try:
            for k in range(round(START / PERIOD)):
                self.tick(request(k * PERIOD, 'line'))
            self.phase = 'entrance_scan'
            cue = self.scan()
            self.phase = 'advance'
            # The assignment is to inspect the end bay even if entrance evidence is weak.
            self.outbound(cue['hint_y_m'])
            self.phase = 'bay_scan'
            self.scan()
            self.withdraw()
        except InterruptedError as exc:
            status = str(exc)
        outputs = [
            node.request(Mode.OFF, raw=self.rig.raw() if j == 0 else sample())
            for j, node in enumerate(self.nodes)
        ]
        off = all(not (v['flags'] or v['pwm'] or v['winch'] or any(v['joints'])) for v in outputs)
        for _ in range(25):
            self.rig.advance(outputs[0])
        error = np.linalg.norm(self.rig.d.xpos[self.rig.segments, :2] - self.rig.initial, axis=1).max()
        checked = len(self.answers) == 2 and self.answers[-1]['side'] == self.source.side
        home = status == 'returned' and error <= 0.12 and abs(outputs[0]['payout_mm']) <= 16
        return {
            'method': self.method,
            'seed': self.source.seed,
            'source_side': self.source.side,
            'status': status,
            'phase': self.phase,
            'elapsed_s': round(self.k * PERIOD, 2),
            'decisions': self.answers,
            'home': bool(home),
            'max_link_home_error_m': round(float(error), 3),
            'final_payout_mm': outputs[0]['payout_mm'],
            'peak_tension_n': self.peak_tension,
            'wrapped_s': round(self.rig.wrapped_s, 3),
            'blind_stops': self.blind_stops,
            'contact': self.rig.hit,
            'outputs_off': off,
            'mission_pass': bool(checked and home and not self.rig.hit and off),
        }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--seed', type=int, default=0)
    cli.add_argument('--side', type=int, choices=(-1, 1), default=1)
    cli.add_argument('--method', choices=('E', 'Ew', 'both'), default='both')
    cli.add_argument(
        '--side-feed', action='store_true', help='Move the entrance cable guide laterally by 370 mm'
    )
    args = cli.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    for method in ('Ew', 'E') if args.method == 'both' else (args.method,):
        with ExitStack() as stack:
            nodes = [stack.enter_context(Scanner()), *(stack.enter_context(Controller()) for _ in range(3))]
            mission = Mission(method, args.seed, args.side, nodes, args.side_feed)
            result = mission.run()
        name = f'{method}_{args.seed}_{args.side}'
        if args.side_feed:
            name += '_sidefeed'
        (OUT / f'{name}.json').write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n')
        write_csv(OUT / f'{name}.csv', mission.trace)
        print(result, flush=True)


if __name__ == '__main__':
    main()
