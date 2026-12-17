# SPDX-License-Identifier: MIT
"""Acquire the cue and navigate without resetting the four QEMU nodes or robot pose."""

import math

import numpy as np
from experiment import write_csv
from foam import AXES
from model import load
from navigation import OUT, Navigator
from online import trial
from rig import LENGTH, Rig
from wire import Mode
from world import Scenario


class ObstacleRig(Rig):
    def __init__(self, fixture):
        super().__init__(load(obstacles=[fixture]))
        self.contact_seen = False
        self.mask = self.m.geom_group == 5

    def inspect(self, data):
        if data.ncon and self.mask[data.contact.geom].any():
            self.contact_seen = True

    def advance(self, board):
        super().advance(board, inspect_step=self.inspect)


class ReviewStation:
    """Stop with the head beyond the slab, before the surveyed end wall at x=3 m."""

    def __init__(self, rig, answer, events):
        self.rig = rig
        self.events = events
        self.direction = answer['side']
        self.planner = Navigator(answer['hint_y_m'] or 0.0)
        self.commanded = (Mode.ARM, 0, 0, 0)
        self.stop_at = None
        events.append([LENGTH, 'start_navigation' if self.direction else 'hold'])

    def command(self, at, board):
        if self.stop_at is not None:
            return None if at - self.stop_at >= 0.5 else (Mode.OFF, 0, 0, 0)
        xy = np.array([board['x_mm'], board['y_mm']]) * 0.001
        yaw = math.radians(board['yaw_mdeg'] * 0.001)
        reason = None
        if self.rig.contact_seen:
            reason = 'collision'
        elif not self.direction:
            reason = 'no_direction'
        elif xy[0] >= 2.50:
            reason = 'review_station'
        elif at - LENGTH >= 30.0:
            reason = 'timeout'
        elif round((at - LENGTH) * 50) % 5 == 0:
            drive = self.planner.drive(self.rig, xy, yaw, self.commanded[2])
            if drive is None:
                reason = 'no_clear_lane'
            else:
                self.commanded = drive
        if reason:
            self.events.append([at, reason])
            self.stop_at = at
            self.commanded = (Mode.OFF, 0, 0, 0)
        return self.commanded


def run_cases(cases):
    OUT.mkdir(parents=True, exist_ok=True)
    datum = Rig().origin
    rows = []
    for chamber, seed, side in cases:
        # Match the CFD solid cell extents exactly, including the mirrored y axis.
        x, y, z = AXES
        fixture = (
            datum[0] + (x[1] + x[2]) / 2,
            datum[1] + side * (y[1] + y[4]) / 2,
            (x[2] - x[1]) / 2,
            (y[4] - y[1]) / 2,
            z[1 if chamber == 'low_slab' else 2],
        )
        for method in ('Ew', 'E'):
            rig = ObstacleRig(fixture)
            result = trial(
                Scenario(chamber, side, seed),
                method=method,
                rig=rig,
                navigation=ReviewStation,
                navigation_seconds=30,
                output=OUT / 'low_slab_session' if seed == 38 and method == 'Ew' else None,
            )
            ans = result['estimate']
            nose = rig.ports()[0]
            row = {
                'field': chamber,
                'side': side,
                'seed': seed,
                'method': method,
                'hint_side': ans['side'],
                'hint_y_m': ans['hint_y_m'],
                'reason': ans['reason'],
                'ending': result['events'][-1][1],
                'contact': int(rig.contact_seen),
                'head_x_m': round(float(nose[0]), 3),
                'head_y_m': round(float(nose[1]), 3),
                'tail_x_m': round(float(rig.d.site('fin').xpos[0] - datum[0]), 3),
                'frames_per_node': result['frames_per_node'],
                'peak_nm': round(result['peak_joint_nm'], 3),
                'cap_s': result['servo_cap_s'],
                'outputs_off': int(result['final_outputs_zero']),
            }
            print(row, flush=True)
            rows.append(row)
    return rows


def main():
    write_csv(OUT / 'coupled.csv', run_cases([('low_slab', 27, 1), ('low_slab', 27, -1), ('baffle', 0, 1)]))
    write_csv(OUT / 'coupled_conflict.csv', run_cases([('low_slab', 38, 1)]))


if __name__ == '__main__':
    main()
