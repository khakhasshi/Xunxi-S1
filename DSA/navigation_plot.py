# SPDX-License-Identifier: MIT
"""Plot paired routes from the navigation trial CSVs. Axes share physical units."""

import csv

import matplotlib as mpl

mpl.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from navigation import COURSES, OUT, Rig


def read(name):
    with (OUT / name).open(encoding='utf-8-sig') as stream:
        return list(csv.DictReader(stream))


def main():
    summary = read('comparison.csv')
    origin = Rig().origin
    fig, axes = plt.subplots(3, 2, figsize=(12, 8), constrained_layout=True)
    examples = [
        ('clear', 0, 1),
        ('block', 0, 1),
        ('block', 0, -1),
        ('left_closed', 0, 1),
        ('corridor', 0, 1),
        ('wall', 0, 1),
    ]
    for ax, (course, seed, side) in zip(axes.flat, examples, strict=True):
        for x, y, hx, hy, _ in COURSES[course]:
            ax.add_patch(
                Rectangle(
                    (x - origin[0] - hx, y - origin[1] - hy),
                    2 * hx,
                    2 * hy,
                    facecolor='#6b7881',
                    edgecolor='#394957',
                )
            )
        for method, color, style in [('Ew', '#db8330', '-'), ('E', '#007f83', '--')]:
            rows = read(f'{course}_{method}_{seed}_{side}.csv')
            ax.plot(
                [float(r['x_m']) for r in rows],
                [float(r['y_m']) for r in rows],
                color=color,
                linestyle=style,
                label=method,
                linewidth=2,
            )
            ax.scatter(float(rows[-1]['x_m']), float(rows[-1]['y_m']), color=color, s=18)
        result = next(
            r
            for r in summary
            if r['course'] == course
            and r['method'] == 'E'
            and int(r['seed']) == seed
            and int(r['source_side']) == side
        )
        ax.set_title(f'{course} | source {"left" if side > 0 else "right"} | {result["outcome"]}')
        ax.set(xlim=(-0.15, 5.35), ylim=(-1.1, 1.1), xlabel='Forward x (m)', ylabel='Left y (m)')
        ax.set_aspect('equal')
        ax.grid(alpha=0.2)
        ax.legend(ncol=2, loc='lower left', fontsize=8)
    fig.suptitle('S1: paired B02 odometry tracks in collision-enabled MuJoCo courses')
    fig.savefig(OUT / 'routes.png', dpi=150)
    plt.close(fig)


if __name__ == '__main__':
    main()
