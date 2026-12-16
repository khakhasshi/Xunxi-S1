# SPDX-License-Identifier: MIT
"""Paired changes of decision, calibration sensitivity and instrument removal tests."""

import csv
from collections import Counter, defaultdict
from dataclasses import replace

import numpy as np
from estimate import NODES, estimate
from experiment import (
    ENVIRONMENTS,
    FIRST,
    HOLDOUT,
    OUT,
    REPEATS,
    Scenario,
    grader,
    motion,
    profile_for,
    scene_run,
    summarize,
    write_csv,
)
from rig import ENDS, PERIOD, WINDOW


def transitions(file, block, matched):
    # Group by experiment, never by row order. Include paired changes in both
    # directions: reporting just the reduction in mistakes hides new errors.
    paired = defaultdict(dict)
    with file.open(encoding='utf-8-sig') as stream:
        for row in csv.DictReader(stream):
            if int(row['source_side']):
                key = tuple(row[k] for k in ('chamber', 'source_side', 'seed', 'first_pose'))
                paired[key][row['method']] = row
    for before, after in [('A*', 'D'), ('D', 'Ew'), ('Ew', 'E'), ('E0', 'E')]:
        counts = Counter((arms[before]['result'], arms[after]['result']) for arms in paired.values())
        errors = np.array(
            [
                [float(arms[m]['wall_error_m']) for m in (before, after)]
                for arms in paired.values()
                if arms[before]['wall_error_m'] and arms[after]['wall_error_m']
            ]
        )
        if len(errors):
            x, y = errors.T
            matched.append(
                {
                    'block': block,
                    'before': before,
                    'after': after,
                    'both_indicated': len(x),
                    'median_before_m': round(float(np.median(x)), 4),
                    'median_after_m': round(float(np.median(y)), 4),
                    'improved': int(np.sum(x > y)),
                    'worsened': int(np.sum(x < y)),
                    'tied_mm': int(np.sum(x == y)),
                }
            )
        for (source, target), count in sorted(counts.items()):
            yield {
                'block': block,
                'before': before,
                'after': after,
                'from_result': source,
                'to_result': target,
                'count': count,
            }


def modified(run, method, *, omit=None, scale=1):
    # Vary only the post-calibration residual within a paired trial; preserve
    # the nuisance realization, the 12 ppm floor used by C and the raw ADC scale.
    views = [
        replace(
            w,
            ppm=w.ppm + (scale - 1) * run['calibration_residual'],
            good=w.good & (np.arange(4) != omit) if omit is not None else w.good,
        )
        for w in run['windows']
    ]
    return estimate(method, views[0], views[1:])


def ablate(block, scenes, seeds):
    rows = []
    nose = motion('line')['ports'][round((ENDS[0] - WINDOW / 2) / PERIOD), 0]
    for scene in scenes:
        for side in [1] if scene in ('clean', 'common') else FIRST:
            for seed in seeds:
                task = Scenario(scene, side, seed)
                ref = task.grade_gradient(nose)
                for first in FIRST:
                    for m in ('C', 'D'):
                        run = scene_run(task, profile_for(m, first))
                        for scale in [0, 1, 2]:
                            ans = modified(run, m, scale=scale)
                            rows.append(
                                {
                                    **grader(task, first, ans, run['log'], ref),
                                    'method': f'{m}_{12 * scale}ppm',
                                }
                            )
                        if m == 'D':
                            for j, node in enumerate(NODES):
                                ans = modified(run, m, omit=j)
                                rows.append(
                                    {**grader(task, first, ans, run['log'], ref), 'method': 'D_no_' + node}
                                )
    methods = list(dict.fromkeys(r['method'] for r in rows))
    return [{'block': block, **row} for row in summarize(rows, scenes, methods)]


def main():
    sensitivity = ablate('development', ENVIRONMENTS, range(REPEATS))
    sensitivity += ablate('holdout', HOLDOUT, range(REPEATS, 2 * REPEATS))
    write_csv(OUT / 'sensitivity.csv', sensitivity)
    changes = []
    matched = []
    for block, file in [('development', 'trials'), ('holdout', 'holdout_trials'), ('wind', 'wind_trials')]:
        changes.extend(transitions(OUT / f'{file}.csv', block, matched))
    write_csv(OUT / 'transitions.csv', changes)
    write_csv(OUT / 'matched_errors.csv', matched)
    for row in sensitivity:
        if row['chamber'] == 'all':
            print(
                row['block'], row['method'], *[row[k] for k in ('correct', 'wrong', 'abstain', 'false_side')]
            )


if __name__ == '__main__':
    main()
