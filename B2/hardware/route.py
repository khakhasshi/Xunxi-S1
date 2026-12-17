# SPDX-License-Identifier: MIT
"""Grid router for the B2 low-current logic board. KiCad DRC is authoritative."""

import heapq
import itertools
import math
from collections import defaultdict

from design import BOARD_H, BOARD_W, HOLES, G, V, pads, parts

GRID = 4  # cells per mm
NORTH = [(1, 0, 10), (-1, 0, 10), (0, 1, 10), (0, -1, 10), (1, 1, 14), (1, -1, 14), (-1, 1, 14), (-1, -1, 14)]


def grid(mm):
    return round(mm * GRID)


class Router:
    def __init__(self):
        self.block = {}
        self.no_via = set()
        self.pins = defaultdict(list)
        self.segments = []
        self.vias = []
        for p in parts.values():
            for i, (u, v, w, h, drill) in enumerate(pads(p.package)):
                x, y = p.x + u, p.y + v
                net = p.pins[i]
                self.obstacle(net or '-', x, y, w, h, 0, drill > 0)
                if net:
                    self.pins[net].append((grid(x), grid(y), drill > 0))
        for x, y in HOLES:
            self.obstacle('-', x, y, 4, 4, 0, True)

    def obstacle(self, net, x, y, w, h, layer, both=False, space=0.305):
        for u in range(grid(x - w / 2) - 4, grid(x + w / 2) + 5):
            for v in range(grid(y - h / 2) - 4, grid(y + h / 2) + 5):
                gap = math.hypot(max(0, abs(u / GRID - x) - w / 2), max(0, abs(v / GRID - y) - h / 2))
                if gap < 0.51:
                    self.no_via.add((u, v))
                if gap >= space:
                    continue
                for side in [0, 1] if both else [layer]:
                    key = (u, v, side)
                    self.block[key] = net if self.block.get(key, net) == net else '-'

    def search(self, net, source, goals):
        x0, y0, tht = source
        costs = {}
        parents = {}
        todo = []

        def dist(x, y):
            if not goals:
                return 0
            return min(
                10 * max(abs(a - x), abs(b - y)) + 4 * min(abs(a - x), abs(b - y)) for a, b, _ in goals
            )

        for l in [0, 1] if tht else [0]:
            start = x0, y0, l
            parents[start] = None
            costs[start] = 0
            heapq.heappush(todo, (dist(x0, y0), 0, start))
        while todo:
            _, value, pos = heapq.heappop(todo)
            if value > costs[pos]:
                continue
            x, y, side = pos
            free = (x, y) not in self.no_via
            if (goals and pos in goals) or (not goals and free):
                steps = []
                while pos is not None:
                    steps.append(pos)
                    pos = parents[pos]
                return steps[::-1]
            prev = parents[pos]
            for dx, dy, w in NORTH + ([(0, 0, 146)] if goals and free else []):
                u, v = x + dx, y + dy
                if u < 4 or v < 4 or u > (BOARD_W - 1) * GRID or v > (BOARD_H - 1) * GRID:
                    continue
                n = u, v, (1 - side if w == 146 else side)
                if self.block.get(n, net) != net:
                    continue
                turn = prev and (x - prev[0] != dx or y - prev[1] != dy)
                cost = value + w + (7 if turn else 0)
                if cost >= costs.get(n, 10**9):
                    continue
                costs[n] = cost
                parents[n] = pos
                heapq.heappush(todo, (cost + dist(u, v), cost, n))
        raise ValueError((net, source, goals))

    def via(self, net, x, y):
        self.vias.append((net, x / GRID, y / GRID))
        self.obstacle(net, x / GRID, y / GRID, 0.60, 0.60, 0, True)

    def track(self, net, path):
        start = path[0]
        last = None
        for a, b in itertools.pairwise(path):
            x, y, l = a
            step = (b[0] - x, b[1] - y, b[2] - l)
            if last != step and start != a:
                self.segments.append((net, start, a))
                start = a
            if l != b[2]:
                self.via(net, x, y)
                start = b
            else:
                self.obstacle(net, x / GRID, y / GRID, 0.16, 0.16, l, space=0.285)
            last = step
        end = path[-1]
        if start != end:
            self.segments.append((net, start, end))

    def run(self, priority=()):
        # Connect power pads to the two continuous internal planes. Plated
        # headers already contact these layers. No through-vias inside pads.
        points = [(net, p) for net in (G, V) for p in self.pins[net] if not p[2]]
        for net, p in sorted(points, key=lambda t: abs(t[1][0] - 38 * GRID) + abs(t[1][1] - 31 * GRID)):
            path = self.search(net, p, None)
            self.track(net, path)
            self.via(net, *path[-1][:2])
        jobs = []
        for net, terminals in self.pins.items():
            if net in (V, G):
                continue
            visited = terminals[:1]
            remaining = terminals[1:]
            while remaining:
                length, src, target = min((math.dist(p[:2], q[:2]), p, q) for p in remaining for q in visited)
                jobs.append((length, net, src, target))
                remaining.remove(src)
                visited.append(src)
        for _, net, src, dst in sorted(jobs, key=lambda job: (job[1] not in priority, job)):
            goals = {(dst[0], dst[1], 0)}
            if dst[2]:
                goals.add((dst[0], dst[1], 1))
            path = self.search(net, src, goals)
            self.track(net, path)
        return self
