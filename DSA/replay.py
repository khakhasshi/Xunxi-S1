# SPDX-License-Identifier: MIT
"""Create a self-contained offline instrument replay with no external scripts or telemetry."""

import csv
import json
from base64 import b64encode
from io import BytesIO

import numpy as np
from experiment import (
    ENVIRONMENTS,
    METHODS,
    REPEATS,
    motion,
    pack_windows,
    profile_for,
    scene_run,
    solve,
)
from foam import AXES, HOLDOUT, REVERSE
from PIL import Image
from rig import ENDS, OUT, PERIOD, ROOT
from world import Scenario

UI = ROOT / 'ui'
STRIDE = 5
PALETTE = ['102734', '144155', '126377', '187f86', '40aa93', '9bc89a', 'e3ca75', 'ffad51', 'eb6336']
NICKNAMES = {
    'open': '直通',
    'cross': '侧风',
    'baffle': '高挡板',
    'clean': '无源',
    'common': '均匀升高',
    'light_cross': '弱侧风',
    'low_slab': '低挡板',
    'away': '外吹侧风',
    'light_away': '外吹弱侧风',
}
LABELS = {
    'A': '头部单点',
    'B': '直列四点',
    'C': '单姿态四点',
    'D': '四点往返扫描',
    'E': '扫描与多源融合',
    'A*': '单头往返扫描',
    'Ew': '扫描与气流',
    'E0': '融合 · 仅起点测风',
}


def scenario_for(chamber, side, choice):
    # Keep the named interventions true even when the trial seed block changes.
    offset = REPEATS if chamber in HOLDOUT else 2 * REPEATS if chamber in REVERSE else 0
    seed = next(i for i in range(offset, offset + REPEATS) if i % 10 == 9) if choice == 9 else offset + choice
    return Scenario(chamber, side, seed)


def png_bytes(data):
    return 'data:image/png;base64,' + b64encode(data).decode('ascii')


def background(scene):
    # z = 0.03 m cell-centre slice shown only as a reference in the viewer.
    field = scene.medium.grid[:, :, 0]
    if scene.side < 0:
        field = field[:, ::-1]
    t = field[:, :, 0] * scene.strength + (110 if scene.chamber == 'common' else 0)
    scale = np.linspace(0, 1, len(PALETTE))
    rgb = np.array([list(bytes.fromhex(c)) for c in PALETTE])
    colors = np.stack(
        [np.interp(np.sqrt(np.clip(np.nan_to_num(t) / 1000, 0, 1)), scale, c) for c in rgb.T], axis=-1
    )
    colors[~np.isfinite(t)] = [44, 51, 62]
    im = Image.fromarray(colors[:, ::-1].transpose(1, 0, 2).astype(np.uint8))
    save = BytesIO()
    im.save(save, format='PNG')
    vectors = []
    for i in range(4, len(field), 9):
        for j in range(4, field.shape[1], 8):
            u = field[i, j, 1:3] * [1, scene.side]
            if np.isfinite(u).all():
                vectors.append(
                    [
                        round(AXES[0][0] + (i + 0.5) * 0.06, 3),
                        round(AXES[1][0] + (j + 0.5) * 0.06, 3),
                        *np.round(u, 4).tolist(),
                    ]
                )
    return {'image': png_bytes(save.getvalue()), 'vectors': vectors}


def positions(log):
    return {
        'links': np.rint(log['links'][::STRIDE] * 1000).astype(int).tolist(),
        'nodes': np.rint(log['ports'][::STRIDE, :, :2] * 1000).astype(int).tolist(),
        'xy': np.rint(log['xy'][::STRIDE] * 1000).astype(int).tolist(),
        'yaw': np.degrees(log['yaw'][::STRIDE]).round(2).tolist(),
        'payout': log['roll_mm'][::STRIDE].tolist(),
        'pose': log['pose'][::STRIDE].tolist(),
    }


def display_sample(ppm, mask):
    return [round(float(np.median(ppm[:, k][mask[:, k]]))) if mask[-1, k] else None for k in range(4)]


def readings(log, ppm, valid):
    mask = valid & log['pump'][:, None]
    return [
        display_sample(ppm[max(0, i - 9) : i + 1], mask[max(0, i - 9) : i + 1])
        for i in range(0, len(ppm), STRIDE)
    ]


def contrasts(windows):
    if len(windows) != 4:
        return [None] * 4
    a, b, c = windows[1:]
    f = (b.time - a.time) / (c.time - a.time)
    delta = (1 - f) * a.ppm + f * c.ppm - b.ppm
    return [round(float(d), 1) if ok else None for d, ok in zip(delta, a.good & b.good & c.good, strict=True)]


def compact(answer):
    data = answer.copy()
    if data.get('profile') is not None:
        data['profile'] = np.round(data['profile'], 5).tolist()
    return data


def make_data():
    payload = {
        'labels': LABELS,
        'scenes': NICKNAMES,
        'ends': ENDS,
        'paths': {},
        'runs': {},
        'maps': {},
        'summary': [],
        'palette': ['#' + s for s in PALETTE],
    }
    for key in ('comparison', 'holdout', 'wind', 'refined'):
        with (OUT / f'{key}.csv').open(encoding='utf-8-sig') as f:
            for row in csv.DictReader(f):
                row['series'] = key
                if row['chamber'] == 'all':
                    row['chamber'] = key
                elif key in ('wind', 'refined'):
                    row['chamber'] = key + '_' + row['chamber']
                payload['summary'].append(row)
    kinds = json.loads((ROOT.parent / 'simulation/model/cad.json').read_text())['links']
    payload['body'] = [s.replace('+', 'D') for s in kinds]
    payload['sprites'] = {
        p.stem: png_bytes(p.read_bytes()) for p in sorted((ROOT.parent / 'B2/station/links').glob('*.png'))
    }
    for chamber in (*ENVIRONMENTS, *HOLDOUT, *REVERSE):
        for side in [1] if chamber in ('clean', 'common') else (1, -1):
            for seed in (0, 6, 9):
                case = scenario_for(chamber, side, seed)
                key = f'{chamber}/{side}/{seed}'
                payload['maps'][key] = background(case)
                for first in (1, -1):
                    profiles = {}
                    answers = {}
                    for method in METHODS:
                        name = profile_for(method, first)
                        if name not in profiles:
                            run = scene_run(case, name)
                            profiles[name] = run
                            if name not in payload['paths']:
                                payload['paths'][name] = positions(motion(name))
                        answers[method] = {'path': name, 'result': compact(solve(method, profiles[name]))}
                    samples = {n: readings(r['log'], r['ppm'], r['valid']) for n, r in profiles.items()}
                    active = profiles[profile_for('D', first)]
                    payload['runs'][key + f'/{first}'] = {
                        'samples': samples,
                        'answers': answers,
                        'wind': active['wind'].round(5).tolist(),
                        'ray': active['ray'],
                        'seed': case.seed,
                        'delta': contrasts(active['windows']),
                    }
    r = json.loads((OUT / 'closed_loop.json').read_text())
    with np.load(OUT / 'closed_loop.npz') as log:
        payload['paths']['closed'] = positions(log)
        views = pack_windows(log, log['ppm'], log['ok'])
        payload['closed'] = {
            'samples': readings(log, log['ppm'], log['ok']),
            'wind': r['wind_m_s'],
            'ray': r['thermal_ray_rad'],
            'result': compact(r['estimate']),
            'seed': r['seed'],
            'delta': contrasts(views),
            'duration': r['frames_per_node'] * PERIOD,
            'key': f'{r["chamber"]}/{r["reference_side"]}/{r["seed"]}',
            'events': r['events'],
        }
    return payload


def main():
    data = make_data()
    doc = (UI / 'lab.html').read_text().replace('/*CSS*/', (UI / 'lab.css').read_text())
    doc = doc.replace('/*PROGRAM*/', (UI / 'lab.js').read_text())
    doc = doc.replace(
        '/*DATA*/', json.dumps(data, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    )
    target = OUT / 'S1_DSA_lab.html'
    target.write_text(doc)
    print(target.name, len(data['runs']), 'paired scene/side/noise/order settings + four-MCU trace')


if __name__ == '__main__':
    main()
