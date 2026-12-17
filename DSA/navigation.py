# SPDX-License-Identifier: MIT
"""Paired Ew/E obstacle trials: replay a blind DSA observation, then drive the free-base snake."""

import argparse
import math
from pathlib import Path

import mujoco as mj
import numpy as np
from experiment import scene_run, solve, write_csv
from model import load
from rig import PERIOD, Rig
from wire import Controller, Mode
from world import Scenario

OUT = Path(__file__).resolve().parent / 'results/navigation'
# World-frame fixtures. Only the plant and post-run grader receive these.
BLOCK = (3.20, 0.0, 0.12, 0.085, 0.22)
COURSES = {
    'clear': (),
    'block': (BLOCK,),
    'left_closed': ((3.20, 0.42, 0.12, 0.52, 0.22),),
    'wall': ((3.20, 0.0, 0.12, 1.0, 0.22),),
    'corridor': ((2.97, 0.28, 0.96, 0.05, 0.22), (2.97, -0.28, 0.96, 0.05, 0.22)),
}
STATION = 5.10  # B02 odometry x, beyond the obstacle by more than the trailing length
ANGLES = np.deg2rad(np.arange(-55.0, 55.1, 0.75))
PADDING = 0.16  # chassis half-width + angular sampling, odometry and tracking allowance


def ranges(rig):
    nose = rig.d.site('nose').xpos.copy()
    head = -rig.d.xmat[rig.eye, [0, 3]]
    angles = ANGLES + math.atan2(head[1], head[0])
    rays = np.column_stack((np.cos(angles), np.sin(angles), np.zeros_like(angles)))
    dist = np.empty(len(angles))
    mj.mj_multiRay(
        rig.m,
        rig.d,
        nose,
        rays.ravel(),
        np.array([0, 0, 0, 0, 0, 1], np.uint8),
        True,
        -1,
        np.empty(len(angles), np.int32),
        dist,
        None,
        len(angles),
        3.2,
    )
    return np.where((dist >= 0) & (dist <= 3.2), np.round(dist, 2), np.inf)


class Navigator:
    """Map first-return endpoints to 4 cm cells; rank bends by clearance, then preference."""

    def __init__(self, hint):
        self.preference = hint
        self.cells = set()
        self.offset = None
        self.bend_end = None

    def waypoint(self, xy, yaw, j01, scan):
        direction = yaw - j01
        nose = (
            xy
            + 0.156 * np.array([math.cos(yaw), math.sin(yaw)])
            + 0.164 * np.array([math.cos(direction), math.sin(direction)])
        )
        valid = np.isfinite(scan)
        angles = ANGLES[valid] + direction
        points = nose + scan[valid, None] * np.column_stack((np.cos(angles), np.sin(angles)))
        self.cells.update(map(tuple, np.rint(points / 0.04).astype(int)))
        cloud = np.asarray(list(self.cells), dtype=float).reshape(-1, 2) * 0.04
        if np.any(scan[np.abs(ANGLES) < 0.22] < 0.19):
            return None
        if self.bend_end is None and len(cloud):
            self.bend_end = max(0.35, cloud[:, 0].min() - 0.35)
        length = self.bend_end or 2.4

        # A smooth lateral transition followed by a straight lane until the tail passes.
        def lateral(x, offset):
            s = np.clip(x / length, 0, 1)
            return offset * s * s * (3 - 2 * s)

        target = np.clip(self.preference, -0.55, 0.55)
        candidates = sorted((i / 20 for i in range(-12, 13)), key=lambda v: abs(v - target))
        if self.offset is not None:
            candidates.insert(0, self.offset)
        for candidate in candidates:
            # Smoothstep's largest second derivative is 6*|offset|/length².
            # An exterior lane may appear clear yet require an unrealistically
            # sharp bend before the mouth of a short corridor.
            if 6 * abs(candidate) / length**2 > .85:
                continue
            if len(cloud) and np.any(abs(cloud[:, 1] - lateral(cloud[:, 0], candidate)) < PADDING):
                continue
            self.offset = float(candidate)
            return math.atan2(lateral(xy[0] + 0.65, candidate) - xy[1], 0.65)
        return None

    def drive(self, rig, xy, yaw, previous_bias, *, straight=False):
        # Only the beam returns and quantized joint angle leave the virtual instruments.
        j01 = math.radians(round(math.degrees(rig.d.qpos[rig.q[0]]), 1))
        heading = 0.0 if straight else self.waypoint(xy, yaw, j01, ranges(rig))
        if heading is None:
            return None
        desired = np.clip(-16000 * (heading - yaw), -1500, 1500)
        steer = round(np.clip(desired, previous_bias - 160, previous_bias + 160))
        return Mode.DRIVE, 155, steer, 0


def trial(course, method, seed, side, straight=False):
    observation = scene_run(Scenario('cross', side, seed), 'aba_left')
    answer = solve(method, observation)
    rig = Rig(load(obstacles=COURSES[course]))
    planner = Navigator(answer['hint_y_m'] or 0)
    obstacles = np.where(rig.m.geom_group == 5)[0]
    body = np.where((rig.m.geom_bodyid != 0) & (rig.m.geom_contype != 0))[0]
    clearance = math.inf
    touched = False
    obstacle_mask = rig.m.geom_group == 5

    def inspect(data):
        nonlocal touched
        if not touched and data.ncon:
            touched = bool(obstacle_mask[data.contact.geom].any())

    cmd = (Mode.OFF, 0, 0, 0)
    outcome = None
    peak = cap = tension = 0.0
    trace = []
    with Controller() as controller:
        for k in range(2100):
            board = controller.request(*cmd, raw=rig.raw())
            xy = np.array([board['x_mm'], board['y_mm']]) * 0.001
            yaw = math.radians(board['yaw_mdeg'] * 0.001)
            if board['faults']:
                outcome = 'fault'
            if touched:
                outcome = 'collision'
            if k % 5 == 0:
                # Scoring data and scan generation are outside the policy.
                if len(obstacles):
                    distances = (
                        mj.mj_geomDistance(rig.m, rig.d, int(o), int(b), 3.5, None)
                        for o in obstacles
                        for b in body
                    )
                    clearance = min(clearance, min(distances))
                trace.append(
                    {
                        't_s': round(k * PERIOD, 2),
                        'x_m': round(float(xy[0]), 3),
                        'y_m': round(float(xy[1]), 3),
                        'tail_x_m': round(float(rig.d.site('fin').xpos[0] - rig.origin[0]), 3),
                        'yaw_deg': round(math.degrees(yaw), 2),
                        'lane_m': planner.offset,
                    }
                )
            if outcome is None and k >= 25:
                if not answer['side']:
                    outcome = 'no_direction'
                elif xy[0] >= STATION:
                    outcome = 'station'
                elif k % 5 == 0:
                    drive = planner.drive(rig, xy, yaw, cmd[2], straight=straight)
                    if drive is None:
                        outcome = 'no_clear_lane'
                    else:
                        cmd = drive
            if k == 15:
                cmd = (Mode.ARM, 0, 0, 0)
            if outcome is not None:
                break
            rig.advance(board, inspect_step=inspect)
            peak = max(peak, rig.servo_peak_nm)
            cap += rig.servo_cap_s
            tension = max(tension, board['pull_cn'] * 0.01)
        else:
            outcome = 'timeout'
        # Score coast-down for every terminal condition, including a timeout.
        board = controller.request(Mode.OFF, raw=rig.raw())
        assert not board['pwm'] and not board['winch']
        for _ in range(25):
            rig.advance(board, inspect_step=inspect)
            board = controller.request(Mode.OFF, raw=rig.raw())
    if touched:
        outcome = 'collision'
    # Conservative world-x lower bound of *all* collision geometries, including axles.
    ax = rig.d.geom_xmat[body].reshape(-1, 3, 3)[:, 0, :]
    bounds = rig.m.geom_aabb[body]
    rear = np.min(rig.d.geom_xpos[body, 0] + (ax * bounds[:, :3]).sum(1) - (abs(ax) * bounds[:, 3:]).sum(1))
    passed = outcome == 'station' and all(rear > x + hx for x, _, hx, _, _ in COURSES[course])
    return {
        'course': course,
        'method': method,
        'seed': seed,
        'source_side': side,
        'hint_side': answer['side'],
        'reason': answer['reason'],
        'hint_y_m': answer['hint_y_m'],
        'lane_m': planner.offset,
        'outcome': outcome,
        'passed': int(passed),
        'touch': int(touched),
        'rear_x_m': round(float(rear - rig.origin[0]), 3),
        'min_gap_m': None if not obstacles.size else round(clearance, 4),
        'peak_nm': round(peak, 3),
        'cap_s': round(cap, 3),
        'tension_n': round(tension, 2),
        'time_s': round(k * PERIOD, 2),
    }, trace


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--course', choices=COURSES)
    cli.add_argument('--method', choices=('Ew', 'E'))
    args = cli.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    for course in [args.course] if args.course else COURSES:
        for seed, side in [(0, 1), (0, -1), (6, 1)] if course == 'block' else [(0, 1)]:
            for method in [args.method] if args.method else ('Ew', 'E'):
                result, trace = trial(course, method, seed, side)
                print(result, flush=True)
                rows.append(result)
                write_csv(OUT / f'{course}_{method}_{seed}_{side}.csv', trace)
    if not args.course and not args.method:
        control, _ = trial('block', 'Ew', 0, 1, straight=True)
        assert control['touch'], 'The unsteered control must collide with the central block'
        write_csv(OUT / 'straight_control.csv', [control])
        write_csv(OUT / 'comparison.csv', rows)


if __name__ == '__main__':
    main()
