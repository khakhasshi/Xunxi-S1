# SPDX-License-Identifier: MIT
"""Forward grid search for the editable world, using accumulated range returns only."""

import math

import numpy as np
from navigation import ANGLES, PADDING
from wire import Mode


class FieldRoute:
    def __init__(self):
        self.preference = 0.0
        self.cells = set()
        self.ys = np.arange(-16, 17) * 0.1
        self.plan = []
        self.phase = 'drive'
        self.reason = ''
        self.turn = 0
        self.anchor = None
        self.retreat_x = None
        self.maneuvers = 0

    def route(self, nose, cloud):
        # Search connected, forward-progressing grid paths. Unlike the bench
        # lane family, successive barriers need not admit the same y offset.
        xs = np.arange(nose[0] + 0.1, min(5.95, nose[0] + 3.4) + 0.05, 0.1)
        if not len(xs):
            return []
        free = np.ones((len(xs), len(self.ys)), bool)
        for x, y in cloud:
            # Include rear-side uncertainty of an observed face, until more of
            # the object comes into view. Gaps remain subject to body clearance.
            rows = (xs >= x - 0.13) & (xs <= x + 0.30)
            free[rows] &= abs(self.ys - y) >= PADDING
        costs = np.full(len(self.ys), np.inf)
        costs[np.argmin(abs(self.ys - nose[1]))] = 0.0
        parents = []
        for mask in free:
            choices = np.stack(
                [
                    np.r_[[np.inf] * 2, costs[:-2]] + 0.23,
                    np.r_[np.inf, costs[:-1]] + 0.145,
                    costs + 0.1,
                    np.r_[costs[1:], np.inf] + 0.145,
                    np.r_[costs[2:], [np.inf] * 2] + 0.23,
                ]
            )
            best = choices.argmin(axis=0)
            costs = choices.min(axis=0) + 0.009 * abs(self.ys - self.preference)
            costs[~mask] = np.inf
            if not np.isfinite(costs).any():
                return []
            parents.append(best - 2)
        j = int(np.argmin(costs + 0.5 * abs(self.ys - self.preference)))
        path = []
        for x, parent in zip(xs[::-1], parents[::-1], strict=True):
            path.append((float(x), float(self.ys[j])))
            j += int(parent[j])
        return path[::-1]

    def command(self, xy, yaw, j01, scan, rear_clear):
        direction = yaw - j01
        nose = (
            xy
            + 0.156 * np.array([math.cos(yaw), math.sin(yaw)])
            + 0.164 * np.array([math.cos(direction), math.sin(direction)])
        )
        ok = np.isfinite(scan)
        angles = ANGLES[ok] + direction
        pts = nose + scan[ok, None] * np.column_stack((np.cos(angles), np.sin(angles)))
        self.cells.update(map(tuple, np.rint(pts / 0.04).astype(int)))
        cloud = np.asarray(list(self.cells), dtype=float).reshape(-1, 2) * 0.04
        if self.phase == 'reverse':
            if not rear_clear:
                self.reason = '后向测距或尾部场界余量不足，无法完成调头'
                return None
            if xy[0] > self.retreat_x:
                return Mode.DRIVE, -100, 3000 * self.turn, 0
            self.phase = 'align'
        if self.phase == 'prepare':
            if xy[0] < self.anchor and np.min(scan) > 0.22:
                return Mode.DRIVE, 150, -3000 * self.turn, 0
            self.phase = 'reverse'
            return Mode.ARM, 0, 0, 0
        self.plan = self.route(nose, cloud)
        if not self.plan:
            self.reason = '当前测距地图内未找到有余量的前进通道；未判定全场不可达'
            return None
        if np.any(scan[np.abs(ANGLES) < 0.20] < 0.16):
            self.reason = '蛇头前方间隙不足，当前姿态无法安全继续'
            return None
        # Steer towards the next constriction early enough for a long body.
        front = cloud[(cloud[:, 0] > nose[0] - 0.38) & (cloud[:, 0] < nose[0] + 2.3)]
        target = self.preference
        if len(front):
            edge = front[:, 0].min()
            gate_x = max(nose[0] + 0.1, edge + 0.15)
            target = float(np.interp(gate_x, *np.asarray(self.plan).T))
            gate_y = front[front[:, 0] < edge + 0.25, 1]
            next_faces = front[front[:, 0] > edge + 0.45, 0]
            if len(next_faces) and next_faces.min() - nose[0] < 1.35:
                next_lane = float(np.interp(next_faces.min() + 0.12, *np.asarray(self.plan).T))
                blend = float(np.clip((nose[0] - edge + 0.32) / 0.65, 0.0, 0.85))
                target += (next_lane - target) * blend
            if gate_y.min() - 0.13 < xy[1] < gate_y.max() + 0.13:
                # A geometric path may demand more curvature than a straight
                # launch supplies. Use one measured three-point approach.
                span = max(0.1, edge - nose[0])
                required = target - nose[1]
                predicted = span * math.tan(yaw) + np.sign(required) * 0.14 * span**2
                if (
                    self.maneuvers < 2
                    and abs(required) > 0.27
                    and abs(required - predicted) > 0.13
                    and edge - xy[0] > 0.70
                ):
                    self.maneuvers += 1
                    self.turn = 1 if required > 0 else -1
                    self.anchor = min(max(xy[0], 0.0) + 0.72, edge - 0.58)
                    self.retreat_x = max(-0.29, xy[0] - 0.28)
                    self.phase = 'prepare'
                    return Mode.DRIVE, 150, -3000 * self.turn, 0
        # Track at the sensing end, not the wheel axle 0.32 m behind it.
        # Anticipate countersteering before entering the next, opposite gate.
        aim = math.atan2(target - (0.5 * nose[1] + 0.5 * xy[1]), 0.67)
        bias = round(np.clip(-25000 * (aim - yaw), -3000, 3000))
        self.phase = 'drive'
        return Mode.DRIVE, 150, bias, 0
