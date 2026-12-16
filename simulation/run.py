# SPDX-License-Identifier: MIT
"""Run S1 rigid-body trials and save numerical results before rendering anything."""

import argparse
import csv
import json
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, replace
from pathlib import Path
from time import perf_counter

import mujoco as mj
import numpy as np
from land import CONTROL_DT, SAMPLE_DT, Trial, run
from model import CAD, DRIVES, HERE, POWER, SPINE, load

RESULTS = HERE / 'results'
NORMAL = Trial()
FAST = Trial(
    'fast_mismatch', swing_deg=CAD['swing'], period_s=3.5, speed_m_s=0.12, trim_deg=(0.0,) * 5, line_gain=0.0
)
CASES = {
    t.label: t
    for t in [
        NORMAL,
        replace(NORMAL, label='straight', swing_deg=0.0, line_gain=0.0),
        replace(NORMAL, label='wave', speed_m_s=0.0),
        replace(NORMAL, label='wheel_lead', wheel_ramp=0.5),
        replace(NORMAL, label='staged', wheel_ramp=0.5, yaw_spread=0.25),
        replace(NORMAL, label='open_loop', line_gain=0.0),
        replace(NORMAL, label='untrimmed', trim_deg=(0.0,) * 5),
        replace(FAST, label='fast_wave', speed_m_s=0.0),
        FAST,
        replace(NORMAL, label='mu045', mu=0.45),
        replace(NORMAL, label='mu090', mu=0.90),
        replace(NORMAL, label='half_step', dt=0.0005),
        replace(FAST, label='idle', swing_deg=0.0, speed_m_s=0.0, period_s=1.0, cycles=3),
    ]
}


def save_csv(path, data):
    columns = {'time_s': data['t'], 'forward_m': data['forward_m'], 'vx_200ms_m_s': data['vx_200ms']}
    for name in ('com', 'nose', 'tail'):
        for i, ax in enumerate('xyz'):
            columns[f'{name}_{ax}_m'] = data[name][:, i]
    for name in ('heading', 'head_yaw', 'head_pitch', 'steer'):
        columns[name + '_deg'] = np.degrees(data[name])
    columns['max_abs_roll_deg'] = np.degrees(np.max(np.abs(data['roll']), axis=1))
    columns['width_bound_m'] = np.ptp(data['envelope'], axis=1)
    columns['envelope_min_y_m'] = data['envelope'][:, 0]
    columns['envelope_max_y_m'] = data['envelope'][:, 1]
    columns['support_N'] = data['loads'].sum(axis=1) + data['skid_load']
    columns['skid_N'] = data['skid_load']
    columns['positive_work_J'] = data['work'].sum(axis=1)
    drive_force = data['slip'][:, 1, 2]
    columns['drive_slip_m_s'] = np.divide(
        data['slip'][:, 1, 0], drive_force, out=np.full_like(drive_force, np.nan), where=drive_force > 1e-8
    )
    for i in range(1, len(SPINE)):
        columns[f'B{i:02d}_load_N'] = data['loads'][:, i]
    for i, name in enumerate(SPINE):
        columns[name + '_cmd_deg'] = np.degrees(data['target'][:, i])
        columns[name + '_deg'] = np.degrees(data['q'][:, i])
        columns[name + '_Nm'] = data['tau'][:, i]
    for i, name in enumerate(POWER, len(SPINE)):
        columns[name + '_rpm'] = data['qd'][:, i] * 30 / np.pi
        columns[name + '_Nm'] = data['tau'][:, i]
    with path.open('w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f, lineterminator='\n')
        w.writerow(columns.keys())
        w.writerows(
            [f'{v:.7g}' if np.isfinite(v) else '' for v in row] for row in zip(*columns.values(), strict=True)
        )


def solve(args):
    cfg, directory, suite = args
    tic = perf_counter()
    summary, data = run(cfg)
    if not all(np.isfinite(a).all() for a in data.values()):
        raise ArithmeticError('Non-finite trajectory in ' + cfg.label)
    # Keep traces used in the videos, startup study and drag comparison.
    if not suite or cfg.label in ('land', 'straight', 'wave', 'fast_mismatch', 'staged'):
        np.savez_compressed(directory / (cfg.label + '.npz'), **data)
    if not suite or cfg.label == 'land':
        save_csv(directory / (cfg.label + '.csv'), data)
    print(
        f'{cfg.label:15} vx={summary["vx_m_s"]:.4f} m/s   Δy={summary["dy_m"]:+.3f} m   '
        f'yaw rms={summary["yaw_rms_deg"]:.2f}°   slip={summary["drive_slip_m_s"] * 1000:.1f} mm/s   '
        f'peak={summary["max_joint_nm"]:.2f} Nm   {perf_counter() - tic:.1f}s wall',
        flush=True,
    )
    return {k: (v.item() if isinstance(v, np.generic) else v) for k, v in summary.items()}


def checks(table):
    land = table['land']
    fine = table['half_step']
    idle = table['idle']
    delta = abs(fine['vx_m_s'] - land['vx_m_s']) / max(1e-6, abs(land['vx_m_s']))
    support = max(abs(1 - r['mean_support_n'] / r['weight_n']) for r in table.values())
    drift = float(np.hypot(idle['dx_m'], idle['dy_m']))
    checks = {
        'step_speed_relative_difference': delta,
        'max_mean_support_relative_error': support,
        'idle_drift_m': drift,
        'min_up_in_suite': min(r['min_up'] for r in table.values()),
        'step_max_drive_load_difference_n': max(
            abs(fine[f'B{i:02d}_load_n'] - land[f'B{i:02d}_load_n']) for i in DRIVES
        ),
        'max_penetration_mm': max(r['max_penetration_mm'] for r in table.values()),
        'max_self_contacts': max(r['max_self_contacts'] for r in table.values()),
    }
    # Acceptance limits concern numerical behaviour, not field performance.
    if (
        drift > 0.001
        or delta > 0.05
        or support > 0.06
        or checks['min_up_in_suite'] < 0.98
        or checks['step_max_drive_load_difference_n'] > 1.0
        or land['support_std_n'] > 2.0
        or checks['max_penetration_mm'] > 1.5
        or checks['max_self_contacts']
        or land['vx_m_s'] <= 0
    ):
        raise RuntimeError(f'Check integration/contact model: {checks}')
    return checks


def execute(trials, directory, jobs=1, suite=False):
    directory.mkdir(exist_ok=True, parents=True)
    tasks = [(cfg, directory, suite) for cfg in trials]
    if jobs > 1:
        with ProcessPoolExecutor(max_workers=jobs) as pool:
            rows = list(pool.map(solve, tasks))
    else:
        rows = [solve(task) for task in tasks]
    table = {r['label']: r for r in rows}
    if suite:
        check = checks(table)
        print('Numerical checks:', check)
        model = load()
        report = {
            'mujoco': mj.mj_versionString(),
            'model': 'S1_land.xml',
            'nv': model.nv,
            'nq': model.nq,
            'bodies_excluding_world': model.nbody - 1,
            'nu': model.nu,
            'control_hz': 1 / CONTROL_DT,
            'log_hz': 1 / SAMPLE_DT,
            'checks': check,
            'trials': table,
        }
        (directory / 'suite.json').write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
        with (directory / 'comparison.csv').open('w', encoding='utf-8-sig', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator='\n')
            writer.writeheader()
            for r in rows:
                writer.writerow({k: round(v, 7) if isinstance(v, float) else v for k, v in r.items()})
    else:
        r = rows[0]
        (directory / (r['label'] + '.json')).write_text(json.dumps(r, indent=2, allow_nan=False) + '\n')
    return table


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    modes = cli.add_mutually_exclusive_group()
    modes.add_argument('--case', choices=CASES, default='land')
    modes.add_argument('--suite', action='store_true', help='Run all comparisons including numerical checks')
    cli.add_argument('--jobs', type=int, default=1, help='Parallel processes for independent trials')
    cli.add_argument('--output', type=Path)
    cli.add_argument(
        '--trim',
        dest='trim_deg',
        nargs=5,
        type=float,
        metavar=('J02', 'J05', 'J08', 'J11', 'J14'),
        help='Pitch target offsets in degrees',
    )
    cli.add_argument('--wheel-ramp', type=float, help='Wheel speed ramp duration as a fraction of one period')
    cli.add_argument(
        '--yaw-spread', type=float, help='First to last yaw onset delay as a fraction of one period'
    )
    for flag, attr in [
        ('swing', 'swing_deg'),
        ('period', 'period_s'),
        ('speed', 'speed_m_s'),
        ('friction', 'mu'),
        ('step', 'dt'),
        ('gain', 'line_gain'),
        ('phase', 'phase_deg'),
        ('cycles', 'cycles'),
    ]:
        cli.add_argument('--' + flag, dest=attr, type=int if flag == 'cycles' else float)
    options = cli.parse_args()
    settings = {k: v for k, v in vars(options).items() if k in asdict(NORMAL) and v is not None}
    if options.jobs < 1:
        cli.error('--jobs must be positive')
    if 'trim_deg' in settings:
        settings['trim_deg'] = tuple(settings['trim_deg'])
    if options.suite and settings:
        cli.error('Use --case for custom parameters')
    if options.suite:
        execute(CASES.values(), options.output or RESULTS, options.jobs, True)
    else:
        cfg = CASES[options.case]
        if settings:
            cfg = replace(cfg, label='custom', **settings)
        try:
            cfg.check()
        except ValueError as error:
            cli.error(str(error))
        execute([cfg], options.output or RESULTS / 'runs')
