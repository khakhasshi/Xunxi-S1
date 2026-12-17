# SPDX-License-Identifier: MIT
"""Plot measured gallery tracks, CFD slice and drawbar tension from paired mission logs."""

import csv
import json

import matplotlib as mpl

mpl.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
import numpy as np
from experiment import write_csv
from foam import GALLERY_SOLIDS
from gallery import OUT
from world import field


def main():
    summary = []
    for f in sorted(OUT.glob('*.json')):
        r = json.loads(f.read_text())
        summary.append(
            {
                'run': f.stem,
                'seed': r['seed'],
                'method': r['method'],
                'truth_side': r['source_side'],
                'entrance_reason': r['decisions'][0]['reason'],
                'bay_hint_side': r['decisions'][-1]['side'] if len(r['decisions']) == 2 else None,
                'stop': r['status'],
                'max_link_error_m': r['max_link_home_error_m'],
                'payout_mm': r['final_payout_mm'],
                'peak_n': r['peak_tension_n'],
                'corner_s': r['wrapped_s'],
                'contact': r['contact'],
                'mission_pass': r['mission_pass'],
            }
        )
    write_csv(OUT / 'score.csv', summary)
    fig, (ax, tension) = plt.subplots(2, 1, figsize=(11, 6), constrained_layout=True)
    cloud = field('gallery')
    im = ax.imshow(
        cloud.grid[:, :, 0, 0].T,
        extent=[cloud.low[0], cloud.high[0], cloud.low[1], cloud.high[1]],
        origin='lower',
        cmap='Blues',
        vmin=0,
        vmax=1,
        aspect='equal',
    )
    fig.colorbar(im, ax=ax, label='Tracer fraction, z = 0.03 m', shrink=0.8)
    for a, b, c, d, _ in GALLERY_SOLIDS:
        ax.add_patch(Rectangle((a, c), b - a, d - c, color='#59616b'))
    for key, color in [('E_0_1', '#136b65'), ('E_0_1_sidefeed', '#b65a1a')]:
        with (OUT / f'{key}.csv').open(encoding='utf-8-sig') as f:
            rows = list(csv.DictReader(f))
        tension.plot(
            [float(v['time_s']) for v in rows],
            [float(v['pull_n']) for v in rows],
            label='side guide' if 'sidefeed' in key else 'centre guide',
            color=color,
        )
        if 'sidefeed' in key:
            for phase, style in [('advance', '-'), ('withdraw', '--')]:
                pts = [v for v in rows if v['phase'] == phase]
                ax.plot(
                    [float(v['x_m']) for v in pts],
                    [float(v['y_m']) for v in pts],
                    color='#ae3f27' if phase == 'withdraw' else '#00786c',
                    ls=style,
                    label='B02 ' + phase,
                )
            pts = [v for v in rows if v['phase'] == 'bay_scan']
            ax.plot(float(pts[-1]['x_m']), float(pts[-1]['y_m']), 'o', color='black', label='bay resample')
            ax.scatter(0, 0, marker='x', color='black', label='entry datum')
    ax.legend(loc='upper left', ncols=2, fontsize=8)
    ax.set(
        xlabel='Forward (m)',
        ylabel='Left (m)',
        title='Damaged service gallery | marker and paths are reference poses, not odometry',
    )
    tension.set(
        xlabel='Mission time (s)',
        ylabel='Simulated tension (N)',
        title='Same left-side inlet and noise seed; only cable guide placement changes',
    )
    tension.grid(alpha=0.25)
    tension.legend()
    fig.savefig(OUT / 'mission.png', dpi=155)
    plt.close(fig)


if __name__ == '__main__':
    main()
