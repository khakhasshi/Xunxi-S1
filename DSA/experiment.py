# SPDX-License-Identifier: MIT
"""Paired A–E study with an extra one-moving-sensor control and withheld CFD truth."""

import csv
import json
import math
from collections import Counter
from functools import lru_cache

import numpy as np
from estimate import METHODS, MIN_GRADIENT, Y_GRID, estimate, reduce_window
from foam import CASES, HOLDOUT, REVERSE
from rig import ENDS, NAMES, OUT, PERIOD, PROFILES, WINDOW
from world import Instruments, Scenario, field

ENVIRONMENTS = (*CASES, 'clean', 'common')
CROSSED = ('cross', 'away', 'light_cross', 'light_away')
REPEATS = 24
FIRST = (1, -1)


def profile_for(method, first):
    if method in ('A', 'B'):
        return 'line'
    return ('fixed_' if method == 'C' else 'aba_') + ('left' if first > 0 else 'right')


@lru_cache(None)
def motion(name):
    with np.load(PROFILES / f'{name}.npz') as logs:
        return dict(logs)


@lru_cache(None)
def environment(name, chamber, side, spacing_mm):
    q = motion(name)
    return field('open' if chamber in ('clean', 'common') else chamber, spacing_mm).lookup(q['ports'], side)


def pack_windows(log, calibrated, ok):
    return [reduce_window(log['time'], log['xy'], calibrated, ok, log['pump'], end, WINDOW) for end in ENDS]


def scene_run(scenario, profile):
    q = motion(profile)
    cloud = environment(profile, scenario.chamber, scenario.side, scenario.spacing_mm)
    excess = cloud[:, :, 0] * scenario.strength + (110.0 if scenario.chamber == 'common' else 0.0)
    device = Instruments(scenario.seed, len(q['time']))
    raw = device.replay(excess, q['pump'])
    ppm = raw - device.zero
    windows = pack_windows(q, ppm, device.ok)
    i = round((ENDS[0] - WINDOW / 2) / PERIOD)
    samples = [round((t - WINDOW / 2) / PERIOD) for t in ENDS]
    wind = cloud[samples, :, 1:3] + device.wind_error
    head = q['links'][i, 0] - q['links'][i, 1]
    thermal = scenario.camera(q['ports'][i, 0], math.atan2(head[1], head[0]), q['head_yaw'][i])
    return {
        'log': q,
        'raw': raw,
        'ppm': ppm,
        'valid': device.ok,
        'windows': windows,
        'wind': wind,
        'ray': thermal,
        'calibration_residual': device.offset - device.zero,
    }


def solve(method, run):
    views = run['windows']
    return estimate(
        method,
        views[0],
        views[1:],
        run['wind'] if method in ('E', 'E0', 'Ew') else None,
        run['ray'] if method in ('E', 'E0') else None,
    )


def grader(scenario, first, answer, log, ref):
    # Ground truth enters here, after the estimate. A wrong indication and
    # withholding judgment are both counted, but are different outcomes.
    side = answer['side']
    result = (
        ('correct' if side == scenario.side else 'wrong' if side else 'abstain')
        if scenario.positive
        else ('false' if side else 'quiet')
    )
    gy = float(ref[1])
    truth_direction = int(np.sign(gy)) if abs(gy) >= MIN_GRADIENT else 0
    g = answer['gradient']
    s = answer['gradient_side']
    local = (
        ('correct' if s == truth_direction else 'wrong' if s else 'abstain')
        if truth_direction
        else ('false' if s else 'quiet')
    )

    def rounded(value, n=3):
        return None if value is None else round(float(value), n)

    y = answer['hint_y_m']
    loc_error = direction_error = None
    if scenario.positive and y is not None:
        obs = log['xy'][round((ENDS[0] - WINDOW / 2) / PERIOD), 0]
        x0, y0 = obs
        tx, ty = scenario.target[:2]
        loc_error = abs(y - ty)
        direction_error = abs(math.degrees(math.atan2(y - y0, tx - x0) - math.atan2(ty - y0, tx - x0)))
    stop_time = ENDS[-1] if answer['anomaly'] and answer['method'] != 'A' else ENDS[0]
    view = log['time'] < stop_time
    length = np.linalg.norm(np.diff(log['base'][view], axis=0), axis=1).sum()
    return {
        'chamber': scenario.chamber,
        'source_side': scenario.side if scenario.positive else 0,
        'seed': scenario.seed,
        'first_pose': first,
        'method': answer['method'],
        'detected': int(answer['anomaly']),
        'gy_ref_ppm_m': rounded(gy),
        'gy_est_ppm_m': rounded(g[1] if g else None),
        'gy_noise_scale_ppm_m': rounded(answer['uncertainty_ppm_m']),
        'lateral_lever_mm': rounded(1000 * answer['lateral_lever_m'], 2),
        'local_result': local,
        'side': side,
        'result': result,
        'reason': answer['reason'],
        'y_hint_m': rounded(y),
        'wall_error_m': rounded(loc_error),
        'angle_error_deg': rounded(direction_error),
        'left_score': rounded(answer['left_score'], 4),
        'used_wind': int(answer['wind_used']),
        'used_bearing': int(answer['thermal_used']),
        'assessment_at_s': stop_time,
        'decision_time_s': stop_time if side else None,
        'b02_path_m': rounded(length, 4),
    }


def summarize(rows, scenes, methods=METHODS):
    out = []
    for scene in ('all', *scenes):
        for method in methods:
            group = [r for r in rows if r['method'] == method and (scene == 'all' or r['chamber'] == scene)]
            positive = [x for x in group if x['source_side']]
            negative = [x for x in group if not x['source_side']]
            score = Counter(x['result'] for x in group)
            directional = Counter(x['local_result'] for x in positive)

            def median(key, selection=positive):
                valid = [x[key] for x in selection if x[key] is not None]
                return round(float(np.median(valid)), 4) if valid else None

            out.append(
                {
                    'chamber': scene,
                    'method': method,
                    'positive': len(positive),
                    'negative': len(negative),
                    'anomaly': sum(x['detected'] for x in positive),
                    'correct': score['correct'],
                    'wrong': score['wrong'],
                    'abstain': score['abstain'],
                    'false_side': score['false'],
                    'false_anomaly': sum(x['detected'] for x in negative),
                    'success_pct': round(100 * score['correct'] / len(positive), 2) if positive else None,
                    'local_ref_count': sum(directional[k] for k in ('correct', 'wrong', 'abstain')),
                    'local_correct': directional['correct'],
                    'local_wrong': directional['wrong'],
                    'local_false': directional['false'],
                    'median_wall_error_m': median('wall_error_m'),
                    'median_angle_error_deg': median('angle_error_deg'),
                    'median_t_if_indicated': median('decision_time_s'),
                    'median_path_m': median('b02_path_m'),
                }
            )
    return out


def grid_check(scene='open'):
    p = motion('aba_left')['ports']
    v = field(scene).lookup(p)[..., 0]
    fine = field(scene, 30)
    vf = fine.lookup(p)[..., 0]
    delta = 1000 * (vf - v)
    return {
        'nominal_excess_ppm': 1000,
        'rms_delta_ppm': float(np.sqrt(np.mean(delta**2))),
        'max_delta_ppm': float(abs(delta).max()),
        'fine_cells': int(np.isfinite(fine.grid[..., 0]).sum()),
    }


def write_csv(path, rows):
    with path.open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def compare(scenes, seeds, spacing_mm=60):
    rows = []
    for scene in scenes:
        for side in FIRST if scene in (*CASES, *HOLDOUT, *REVERSE) else [1]:
            for seed in seeds:
                task = Scenario(scene, side, seed, spacing_mm)
                nose = motion('line')['ports'][round((ENDS[0] - WINDOW / 2) / PERIOD), 0]
                ref = task.grade_gradient(nose)
                # Reuse the identical A/B straight observation for both initial
                # directions. These are paired contrasts, not independent samples.
                line = scene_run(task, 'line')
                for first in FIRST:
                    profiles = {'line': line}
                    for method in METHODS:
                        name = profile_for(method, first)
                        if name not in profiles:
                            profiles[name] = scene_run(task, name)
                        run = profiles[name]
                        ans = solve(method, run)
                        rows.append(grader(task, first, ans, run['log'], ref))
    return rows, summarize(rows, scenes)


def main():
    OUT.mkdir(exist_ok=True)
    rows, stats = compare(ENVIRONMENTS, range(REPEATS))
    write_csv(OUT / 'trials.csv', rows)
    write_csv(OUT / 'comparison.csv', stats)
    extra, held = compare(HOLDOUT, range(REPEATS, 2 * REPEATS))
    write_csv(OUT / 'holdout_trials.csv', extra)
    write_csv(OUT / 'holdout.csv', held)
    wind, crossed = compare(CROSSED, range(2 * REPEATS, 3 * REPEATS))
    write_csv(OUT / 'wind_trials.csv', wind)
    write_csv(OUT / 'wind.csv', crossed)
    fine, high = compare(CASES, range(REPEATS), 30)
    write_csv(OUT / 'refined.csv', high)
    checks = []
    for scene in CASES:
        baseline = [r for r in rows if r['chamber'] == scene and r['method'] == 'E']
        refined = [r for r in fine if r['chamber'] == scene and r['method'] == 'E']
        changes = sum(x['side'] != y['side'] for x, y in zip(baseline, refined, strict=True))
        checks.append({'chamber': scene, **grid_check(scene), 'changed_E': changes, 'pairs': len(baseline)})
    write_csv(OUT / 'grid.csv', checks)
    summary = {
        'repeats': REPEATS,
        'positive_scenes': list(CASES),
        'negative_scenes': ['clean', 'common'],
        'trial_rows': len(rows),
        'methods': METHODS,
        'sites': NAMES,
        'grid_check': grid_check(),
        'wall_grid_m': Y_GRID.tolist(),
        'overall': stats[: len(METHODS)],
        'holdout_scenes': HOLDOUT,
        'holdout_rows': len(extra),
        'holdout': held[: len(METHODS)],
        'crossed_scenes': CROSSED,
        'crossed_rows': len(wind),
        'crossed': crossed[: len(METHODS)],
        'refined_rows': len(fine),
        'refinement': checks,
    }
    (OUT / 'study.json').write_text(json.dumps(summary, indent=2, allow_nan=False) + '\n')
    for s in stats[: len(METHODS)]:
        print(
            s['method'],
            'correct/wrong/abstain:',
            s['correct'],
            s['wrong'],
            s['abstain'],
            'false',
            s['false_side'],
            'median absolute wall error (m)',
            s['median_wall_error_m'],
        )
    print('grid verification', summary['grid_check'])


if __name__ == '__main__':
    main()
