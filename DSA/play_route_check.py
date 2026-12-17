# SPDX-License-Identifier: MIT
"""Regression for a staggered-wall sandbox reconstructed from the overhead screenshot."""

import argparse
from contextlib import ExitStack

from playground import Game


def scene(mirror=1):
    return {
        'slot': 3,
        'method': 'E',
        'target': [3.4, 0.7 * mirror],
        'objects': [
            {'kind': kind, 'xy': [x, y * mirror], 'rot': 0}
            for kind, x, y in [
                ('wall', 1.5, -0.2),
                ('pipe', 2.4, 1.3),
                ('crate', 2.1, -0.6),
                ('wall', 2.8, -0.6),
            ]
        ],
    }


def run(cfg):
    with ExitStack() as stack:
        g = Game(cfg, stack)
        while not g.outcome:
            g.step()
        print(g.outcome, g.detail, g.events, flush=True)
        assert g.off()
        return g.outcome


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--mirror', type=int, choices=(-1, 1), default=1)
    args = cli.parse_args()
    assert run(scene(args.mirror)) == 'found'
    closed = scene()
    closed['objects'] = [{'kind': 'wall', 'xy': [1.6, y], 'rot': 0} for y in (-0.7, 0.7)]
    closed['objects'] += [{'kind': 'pipe', 'xy': [1.6, y], 'rot': 1} for y in (-1.62, 1.62)]
    assert run(closed) == 'blocked'
