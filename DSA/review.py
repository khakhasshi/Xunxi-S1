# SPDX-License-Identifier: MIT
"""Render the Chinese DSA review from measured simulation logs and paired CSV tables."""

import csv
import sys

import matplotlib as mpl

mpl.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from blind import observe
from estimate import Y_GRID
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.colors import LinearSegmentedColormap, PowerNorm
from replay import LABELS, NICKNAMES, PALETTE
from rig import ENDS, NAMES, OUT, PROFILES, ROOT, WINDOW
from world import field

sys.path.insert(0, str(ROOT.parent))
from B2.report import (
    BLUE,
    GRID,
    INK,
    MUTED,
    NAVY,
    ORANGE,
    PALE,
    TEAL,
    WHITE,
    fonts,
    load,
    panel,
    rect,
    table,
    txt,
)

WARM = '#E6912C'
CORAL = '#C14D43'
MINT = '#68E5C6'
SLATE = '#C2D2D8'
PENS = [ORANGE, TEAL, BLUE, '#AD5176']
ORDER = ['A', 'B', 'C', 'A*', 'D', 'Ew', 'E', 'E0']
CMAP = LinearSegmentedColormap.from_list('DSA', ['#' + p for p in PALETTE])


def records(name):
    with (OUT / f'{name}.csv').open(encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))


def block(name, scene='all'):
    return {r['method']: r for r in records(name) if r['chamber'] == scene}


def page(num, title, sub):
    f = plt.figure(figsize=(15, 10), facecolor=WHITE)
    rect(f, 0, 0.883, 1, 0.117, NAVY)
    rect(f, 0.04, 0.910, 0.005, 0.063, '#FFB446')
    txt(f, 0.06, 0.952, title, 22.5, WHITE)
    txt(f, 0.061, 0.911, sub, 10.8, '#C7DBE2')
    txt(f, 0.96, 0.951, '寻息 S1   /   DSA', 17, WHITE, 'right')
    txt(f, 0.96, 0.911, f'阵列研究   ·   01       /       {num:02d}   —   06', 10, MINT, 'right')
    rect(f, 0.04, 0.057, 0.92, 0.0014, GRID)
    txt(
        f,
        0.04,
        0.029,
        '仿真研究   /   合成示踪入口，非人员定位。硬件、现场气流和个体差异均未标定。',
        9.5,
        MUTED,
    )
    txt(f, 0.96, 0.029, 'Xunxi S1    ·    khakhasshi & contributors    /    CC BY 4.0', 9, MUTED, 'right')
    return f


def note(f, y, text, strong=False):
    txt(f, 0.045, y, text, 11, TEAL if strong else INK)


def ruler(ax):
    for t in ENDS:
        ax.axvspan(t - WINDOW, t, color='#E4F0F0', zorder=-4)
        ax.axvline(t, color=TEAL, lw=0.6, alpha=0.55, ls='--')
    ax.set_xlabel('仿真时刻 / s', fontsize=9.5)
    ax.set_xlim(0, 36.1)


def plume(ax, chamber, log, annotate=False):
    # Same colour scale for every view. A fixed horizontal slice is a reference
    # for the reader; the simulated probes interpolate at individual heights.
    fs = field(chamber)
    layer = fs.grid[:, :, 0]
    value = layer[:, :, 0] * 1000
    ax.set_facecolor('#293744')
    image = ax.imshow(
        value.T,
        extent=(*[fs.low[0], fs.high[0]], fs.low[1], fs.high[1]),
        origin='lower',
        cmap=CMAP,
        norm=PowerNorm(0.5, vmin=0, vmax=1000),
        interpolation='bilinear',
        aspect='auto',
    )
    x = fs.low[0] + (np.arange(len(layer)) + 0.5) * fs.h
    y = fs.low[1] + (np.arange(layer.shape[1]) + 0.5) * fs.h
    step = 6 if annotate else 10
    v = layer[::step, 3::7, 1:3]
    ax.quiver(
        x[::step],
        y[3::7],
        v[:, :, 0].T,
        v[:, :, 1].T,
        scale_units='xy',
        angles='xy',
        scale=0.40,
        color='#CDECF3',
        width=0.0024,
        alpha=0.53,
        pivot='mid',
    )
    ax.axhline(0, color=WHITE, alpha=0.45, ls='--', lw=0.75)
    body = log['links'][470]
    ax.plot(body[:, 0], body[:, 1], lw=6 if annotate else 3, color=NAVY, zorder=3)
    ax.plot(body[:, 0], body[:, 1], lw=2 if annotate else 1, color='#F6CD87', zorder=4)
    ax.scatter(
        *log['ports'][470, :, :2].T,
        s=54 if annotate else 20,
        c=['#FFBC52', MINT, '#90BEFF', '#FF9EBE'],
        edgecolors=NAVY,
        zorder=6,
    )
    ax.plot([2.985] * 2, [0.24, 0.72], color='#FFCF63', lw=5)
    ax.set(xlim=(-1.20, 3.03), ylim=(-0.94, 0.94), xticks=[], yticks=[])
    for spine in ax.spines.values():
        spine.set_visible(False)
    if annotate:
        label = {
            'size': 10.2,
            'color': WHITE,
            'bbox': {'boxstyle': 'round,pad=.32', 'fc': NAVY, 'ec': 'none', 'alpha': 0.88},
        }
        ax.text(-1.08, 0.75, '+Y  左侧', **label)
        ax.text(-1.08, -0.80, '−Y  右侧', **label)
        ax.text(2.87, 0.705, '参考入口  +0.480 m', ha='right', **label)
        ax.text(-0.07, 0.63, '局部气流', **label)
        ax.annotate(
            '', xy=(0.53, 0.33), xytext=(1.42, 0.60), arrowprops={'color': WHITE, 'arrowstyle': '->', 'lw': 2}
        )
        ax.text(0.82, -0.65, '鼻端向右增浓', **label)
        ax.annotate(
            '',
            xy=(0.70, -0.61),
            xytext=(0.70, -0.06),
            arrowprops={'color': '#FFAB8B', 'arrowstyle': '->', 'lw': 2.8},
        )
        for name, position in zip(NAMES, log['ports'][470], strict=True):
            ax.text(
                position[0],
                -0.18,
                name,
                ha='center',
                color=WHITE,
                size=9.8,
                bbox={'pad': 1.4, 'fc': NAVY, 'ec': 'none', 'alpha': 0.78},
            )
    return image


def example(log, run, sensors):
    f = page(
        1,
        '入口在左边，为什么右边浓度更高？',
        '侧风实例   /   同一组四节点测量，分别用气体差分、风速回溯和热斑方位判断。X 向前，Y 向左。',
    )
    answers = {m: observe(sensors, m) for m in ['D', 'Ew', 'E']}
    e = answers['E']
    u = np.median(sensors['wind_m_s'][0], axis=0)
    ax = f.add_axes([0.04, 0.476, 0.59, 0.364])
    plume(ax, 'cross', log, True)
    for m, color in [('D', '#FFBD9E'), ('E', MINT)]:
        hint = answers[m]['hint_y_m']
        ax.plot([0.70, 2.98], [0, hint], ls='--', color=color, lw=1.6, zorder=4)
        ax.scatter(2.98, hint, c=color, s=54, edgecolors=NAVY, zorder=6)
        ax.text(
            2.87,
            hint - 0.13 if m == 'D' else hint - 0.15,
            f'{m}  {hint:+.3f} m',
            ha='right',
            color=color,
            bbox={'boxstyle': 'round,pad=.3', 'fc': NAVY, 'ec': 'none', 'alpha': 0.9},
            size=10.6,
        )
    txt(
        f,
        0.041,
        0.451,
        'OpenFOAM 水平切片  Z = 30 mm  /  归一到入口增量 1,000 ppm；测试种子 0 的实际入口增量 750 ppm。',
        9.4,
        MUTED,
    )
    for y, k, value, detail, color in [
        (
            0.788,
            '01   横向浓度梯度',
            f'{e["gradient"][1]:+.1f} ppm/m',
            '四点镜像差分指向右侧。只用梯度会选错入口侧。',
            CORAL,
        ),
        (
            0.662,
            '02   直列横向气流',
            f'{u[1] * 1000:+.1f} mm/s',
            '气流向右搬运示踪物。逆向外推，入口转到左侧。',
            BLUE,
        ),
        (
            0.536,
            '03   端墙候选位置',
            f'Y = {e["hint_y_m"]:+.3f} m',
            f'热斑方位 {np.degrees(run["thermal_ray_rad"]):+.1f}°，与风速修正后的线索相符。',
            TEAL,
        ),
    ]:
        rect(f, 0.653, y - 0.058, 0.307, 0.110, PALE)
        txt(f, 0.668, y + 0.017, k, 10.4, MUTED)
        txt(f, 0.944, y + 0.018, value, 15.5, color, 'right')
        txt(f, 0.668, y - 0.025, detail, 9.5)
    ax = panel(f, 0.071, 0.155, 0.46, 0.205, '四路校正浓度  /  ppm   ·   竖带为 1.2 s 取样窗')
    for i, (k, color) in enumerate(zip(NAMES, PENS, strict=True)):
        valid = log['ok'][:, i]
        points = np.nonzero(valid)[0]
        ax.plot(log['time'][points], log['ppm'][points, i], color=color, lw=0.4, alpha=0.18)
        chunks = np.array_split(points, 100)
        smoothed = [np.median(log['ppm'][chunk, i]) for chunk in chunks]
        ax.plot(
            [log['time'][chunk].mean() for chunk in chunks],
            smoothed,
            lw=1.65,
            color=color,
            label=k,
        )
    ruler(ax)
    ax.legend(loc='lower right', ncols=4, fontsize=9, frameon=False)
    ax = panel(f, 0.60, 0.155, 0.345, 0.205, '三种外推的候选分布  /  相对权重')
    for method, color, title in [
        ('D', CORAL, 'D  气体'),
        ('Ew', BLUE, 'Ew  加风速'),
        ('E', TEAL, 'E  再加热斑'),
    ]:
        ax.plot(Y_GRID, answers[method]['profile'], color=color, lw=2, label=title)
    ax.axvline(0, c=MUTED, lw=0.8)
    ax.axvline(0.48, c=ORANGE, ls='--', lw=1.4, label='入口真值')
    ax.legend(frameon=False, loc='upper left', fontsize=8.7)
    ax.set_xlabel('右侧    ←    端墙 Y / m    →    左侧', fontsize=9.5)
    note(
        f,
        0.085,
        '只知道端墙 X = 3 m。坐标真值只用于生成环境和评分；候选分布没有经过概率校准。独立复算入口：blind.py + closed_loop.sensors.json。',
        True,
    )
    return f


def geometry(log, run, sensors):
    f = page(
        2,
        '把蛇身当作一把会变形的尺',
        'H00 是鼻端，B03、B09、B13 位于非驱动节。用里程、陀螺和关节反馈还原测点平面位置，比较同一个测点在不同姿态的变化。',
    )
    meta = load(PROFILES / 'aba_left.json')
    ans = run['estimate']
    ax = panel(f, 0.071, 0.553, 0.413, 0.237, '两次相反姿态  /  纵向 m，横向 mm（放大）')
    for end, color, name in [(16.5, TEAL, 'A  左'), (24.0, BLUE, 'B  右')]:
        sel = (log['time'] >= end - WINDOW) & (log['time'] < end)
        body = log['links'][sel].mean(axis=0)
        nodes = log['ports'][sel].mean(axis=0)
        ax.plot(body[:, 0], 1000 * body[:, 1], lw=2.3, c=color, label=name)
        ax.scatter(nodes[:, 0], 1000 * nodes[:, 1], s=60, color=color, edgecolors=WHITE, zorder=3)
    for i, p in enumerate(nodes):
        ax.text(p[0] if i else p[0] - 0.08, [136, -49, 39, -42][i], NAMES[i], color=INK, ha='center')
    ax.set(xlim=(-1.15, 0.85), ylim=(-160, 165))
    ax.legend(loc='upper left', ncols=2, frameon=False)
    ax = panel(f, 0.555, 0.553, 0.393, 0.237, '鼻端和三个参考点的仿真横向位移  /  mm')
    for j, c in enumerate(PENS):
        ax.plot(log['time'], 1000 * log['ports'][:, j, 1], color=c, lw=1.8)
    ruler(ax)
    ax.set_ylim(-155, 170)
    for x, s in zip(ENDS, ['直列', 'A₁', 'B', 'A₂'], strict=True):
        ax.text(x - 0.6, 142, s, ha='center', color=MUTED)
    txt(
        f,
        0.042,
        0.47,
        '四节点闭环记录  /  每窗取有效帧中位数，单位 ppm；Δ 为前后 A 插值到 B 时刻后再减 B。',
        12.6,
        NAVY,
    )
    cells = [('测点', '直列 X / m', '9.4 s   直列', '15.9 s   A₁', '23.4 s   B', '30.9 s   A₂', 'Δ / ppm')]
    for j, node in enumerate(NAMES):
        values = np.array([w['calibrated_ppm'][j] for w in sensors['windows']])
        x = sensors['windows'][0]['estimated_xy_m'][j][0]
        cells.append(
            [
                node,
                f'{x:+.3f}',
                *[f'{v:.2f}' for v in values],
                f'{0.5 * (values[1] + values[3]) - values[2]:+.1f}',
            ]
        )
    table(f, [0.06, 0.16, 0.303, 0.45, 0.59, 0.718, 0.855], cells, 0.424, 0.040)
    note(
        f,
        0.213,
        '原理：同节点作差消去固定偏差；A₁ 与 A₂ 插值抑制线性漂移；再减去跨节点平均变化，扣除纵向位移的影响，拟合横向梯度。',
    )
    note(
        f,
        0.172,
        f'MuJoCo 姿态：直列跨度接近 0，镜像窗跨度 {meta["windows"][1]["span_mm"]:.1f}–{meta["windows"][2]["span_mm"]:.1f} mm。鼻端左右移约 232 mm；阵列差分有效基线 {1000 * ans["lateral_lever_m"]:.1f} mm。',
    )
    note(
        f,
        0.131,
        f'整蛇扫掠宽度估算 {meta["width_m"] * 1000:.1f} mm，按 360 mm 净宽放行。五条轨迹的最大平面测点推算误差 {max(load(p)["max_fk_error_mm"] for p in PROFILES.glob("*.json")):.1f} mm。',
    )
    note(
        f,
        0.09,
        '当有效测点少于 3 个、差分有效基线小于 70 mm 或信号不够强时，四点方案拒绝指向。净宽来自试验台输入，尚无自动净空测量。',
        True,
    )
    return f


def distribution(f, position, data, caption):
    ax = panel(f, *position, caption)
    ids = np.arange(len(ORDER))
    last = np.zeros(len(ORDER))
    for key, col in [('correct', TEAL), ('wrong', CORAL), ('abstain', SLATE)]:
        widths = np.array([100 * int(data[k][key]) / int(data[k]['positive']) for k in ORDER])
        ax.barh(ids, widths, height=0.62, left=last, color=col)
        last += widths
    for j, m in enumerate(ORDER):
        ax.text(
            104,
            j,
            '  /  '.join(data[m][q] for q in ('correct', 'wrong', 'abstain')),
            va='center',
            color=INK,
            size=9.4,
        )
    ax.set(xlim=(0, 144), xticks=[0, 25, 50, 75, 100], yticks=ids, yticklabels=ORDER)
    ax.invert_yaxis()
    ax.set_xticklabels([f'{k}%' for k in [0, 25, 50, 75, 100]])
    ax.grid(False)
    ax.tick_params(length=0, pad=5)
    for s in ax.spines.values():
        s.set_visible(False)


def comparison():
    f = page(
        3,
        '四点扫描主要减少误指，气流决定如何回溯',
        '有源样本全部进入分母，包括拒判。开发组：直通、侧风、高挡板；留出组：弱侧风、低挡板，换用 24 个新种子。',
    )
    dev = block('comparison')
    held = block('holdout')
    for x, s, c in [(0.665, '入口侧正确', TEAL), (0.774, '指向错误', CORAL), (0.87, '不判断', SLATE)]:
        rect(f, x, 0.833, 0.013, 0.015, c)
        txt(f, x + 0.02, 0.841, s, 10)
    distribution(f, [0.071, 0.525, 0.416, 0.246], dev, '开发组  /  每种方案 288 条')
    distribution(f, [0.555, 0.525, 0.409, 0.246], held, '留出组  /  每种方案 192 条')

    def err(row):
        return f'{float(row["median_wall_error_m"]) * 100:.2f} cm' if row['median_wall_error_m'] else '—'

    rows = [('方案', '开发组正确率', '留出组正确率', '开发组误差', '留出组误差', '无定向源误指')]
    for m in ORDER:
        d, h = dev[m], held[m]
        rows.append(
            [
                m + '   ' + LABELS[m],
                f'{float(d["success_pct"]):.1f}%',
                f'{float(h["success_pct"]):.1f}%',
                err(d),
                err(h),
                d['false_side'] + ' / 96',
            ]
        )
    table(f, [0.055, 0.317, 0.462, 0.599, 0.729, 0.85], rows, 0.457, 0.034)
    note(
        f,
        0.141,
        '误差为已给方向样本的端墙横向绝对误差中位数。A、B 的直列观测按两种首扫次序复用；配对记录不是独立任务。',
    )
    note(
        f,
        0.09,
        '温度线索有代价：开发组中，Ew 与 E 都指向的 168 条记录，误差中位数从 8.9 cm 降到 6.1 cm；另有 24 条原本正确的判断因冲突被搁置。',
        True,
    )
    return f


def ablations():
    f = page(
        4,
        '增加参考测点，改变的是哪些判断？',
        '固定干扰、场景、首扫方向和传感器动态。A* 与 D 使用相同的运动轨迹；另做单节点整段失联与剩余标定偏差试验。',
    )
    txt(f, 0.045, 0.831, 'A* 单头 → D 四点：开发组的逐条变化', 12.8, NAVY)
    ax = f.add_axes([0.12, 0.54, 0.30, 0.227])
    tags = ['correct', 'wrong', 'abstain']
    labels = ['正确', '错误', '不判']
    counts = np.zeros((3, 3), int)
    for row in records('transitions'):
        if row['block'] == 'development' and row['before'] == 'A*':
            counts[tags.index(row['from_result']), tags.index(row['to_result'])] = int(row['count'])
    ax.imshow(counts, aspect='auto', cmap=LinearSegmentedColormap.from_list('pairs', [PALE, '#ACDEDB', TEAL]))
    for i, j in np.ndindex(counts.shape):
        ax.text(
            j,
            i,
            str(counts[i, j]),
            color=WHITE if counts[i, j] > 85 else NAVY,
            ha='center',
            va='center',
            fontsize=15,
        )
    ax.set(
        xticks=range(3),
        yticks=range(3),
        xticklabels=labels,
        yticklabels=labels,
        ylabel='A*  单头',
        xlabel='D  四点',
    )
    ax.tick_params(length=0, pad=5)
    ax = panel(f, 0.54, 0.54, 0.403, 0.25, '残留标定偏差与错误指向数  /  288 条有源记录')
    r = {
        v['method']: v
        for v in records('sensitivity')
        if v['block'] == 'development' and v['chamber'] == 'all'
    }
    levels = [0, 12, 24]
    groups = np.arange(3)
    for method, offset, color in [('C', -0.18, WARM), ('D', 0.18, TEAL)]:
        values = [int(r[f'{method}_{k}ppm']['wrong']) for k in levels]
        bars = ax.bar(groups + offset, values, width=0.31, color=color, label=method + '  ' + LABELS[method])
        ax.bar_label(bars, padding=3, color=INK, fontsize=9.6)
    ax.set(
        xticks=groups,
        xticklabels=[f'{x} ppm' for x in levels],
        ylim=(0, 38),
        xlabel='每节点独立固定残差的假设标准差',
    )
    ax.legend(frameon=False, fontsize=9, ncols=2, loc='upper left')
    note(
        f,
        0.443,
        '47 次误指减少到 22 次：其中 31 次改为拒判，仍有 16 次重复误指，另新增 6 次误指。两个方案各有 96 次正确，并非同一批 96 次。',
        True,
    )
    header = ['D 组有效点', '入口侧正确', '入口侧错误', '不判断', '局部方向正确', '局部方向错误']
    rows = [header]
    for key, name in [('D_12ppm', '完整四点'), *[(f'D_no_{s}', f'移除 {s}') for s in NAMES]]:
        d = r[key]
        rows.append(
            [
                name,
                d['correct'],
                d['wrong'],
                d['abstain'],
                d['local_correct'] + ' / ' + d['local_ref_count'],
                d['local_wrong'],
            ]
        )
    table(f, [0.059, 0.229, 0.372, 0.509, 0.648, 0.828], rows, 0.384, 0.036)
    note(
        f,
        0.145,
        '局部方向参考由直列鼻端两侧各 60 mm 的 CFD 差分给出。仅对 |梯度| ≥ 35 ppm/m 的 216 条判分。D 在另外 72 条弱梯度中给过 4 次方向。',
    )
    note(
        f,
        0.094,
        '移除 H00 后，剩余点横摆过小。B09 失联影响较小，但保留第四点可容忍其他参考点的间歇失联。以上是该姿态的结果，不能推出最优布置。',
    )
    return f


def stress(log):
    f = page(
        5,
        '风把信号带离阵列时，可能完全漏检',
        '控制变量：同一侧入口分别施加内吹和外吹横风，再镜像整个场。对照使用新种子 48–71。不同网格复核使用开发组相同种子。',
    )
    for i, key in enumerate(['cross', 'away', 'baffle', 'low_slab']):
        x = 0.04 + i * 0.234
        txt(
            f,
            x,
            0.831,
            ['强侧风 · 内吹', '强侧风 · 外吹', '高挡板 · 480 mm', '低挡板 · 240 mm'][i],
            11.9,
            NAVY,
        )
        ax = f.add_axes([x, 0.64, 0.218, 0.16])
        plume(ax, key, log)
    txt(
        f,
        0.04,
        0.613,
        '相同色标的稳态切片，暖色代表示踪增量高。箭头为计算流场，灰色为挡板。两类挡板的有效扩散率也不同，不能只归因于高度。',
        10,
        MUTED,
    )
    data = [('流场 / 方案 E', '触发初筛', '正确', '错误', '不判断', '主要限制')]
    for group, scene, comment in [
        ('wind', 'cross', '干扰热斑与气体冲突'),
        ('wind', 'away', '信号弱，全部漏过初筛'),
        ('wind', 'light_cross', '干扰热斑与气体冲突'),
        ('wind', 'light_away', '初筛、热斑冲突和鼻端信号弱'),
        ('comparison', 'baffle', '82 条梯度弱，14 条风速差过大'),
        ('holdout', 'low_slab', '34 条风速差过大，31 条不确定'),
    ]:
        r = block(group, scene)['E']
        data.append(
            [
                NICKNAMES[scene],
                r['anomaly'] + ' / ' + r['positive'],
                r['correct'],
                r['wrong'],
                r['abstain'],
                comment,
            ]
        )
    table(f, [0.053, 0.222, 0.35, 0.444, 0.532, 0.65], data, 0.566, 0.035)
    note(
        f,
        0.306,
        '60 → 30 mm 网格复核  /  入口增量 1,000 ppm；沿左起镜像轨迹的四测点计算浓度差；最后一列比较方案 E 的侧向输出。',
        True,
    )
    mesh = [('开发组流场', '粗网格流体单元', '细网格流体单元', 'RMS 差 / ppm', '最大差 / ppm', '输出变化')]
    for r in records('grid'):
        key = r['chamber']
        total = load(ROOT / 'fields' / f'{key}_60mm.json')['cells']
        mesh.append(
            [
                NICKNAMES[key],
                f'{total:,}',
                f'{int(r["fine_cells"]):,}',
                f'{float(r["rms_delta_ppm"]):.3f}',
                f'{float(r["max_delta_ppm"]):.3f}',
                r['changed_E'] + ' / ' + r['pairs'],
            ]
        )
    table(f, [0.055, 0.211, 0.375, 0.546, 0.70, 0.86], mesh, 0.254, 0.033)
    note(
        f,
        0.087,
        'E 的方向未变，D 在侧风下的误指却从 22 增至 39。弱梯度和门槛附近的决策对离散误差敏感。未建模瞬态回流、机身扰流与进气串扰。',
    )
    return f


def control(log, run):
    f = page(
        6,
        '从浓度判断到四节点闭环转向',
        '1 个 DSA 主控 + 3 个 B2 辅助 QEMU 实例，20 ms 交换一次串口帧。上位机决定姿态与方向，外部伺服器每 2 ms 限矩，MuJoCo 每 1 ms 积分。',
    )
    ax = panel(f, 0.074, 0.574, 0.409, 0.215, '示例 · B02 推算航向  /  °')
    ruler(ax)
    ax.plot(log['time'], np.degrees(log['yaw']), c=BLUE, lw=1.9)
    ax.axhline(0, ls=':', c=MUTED, lw=0.8)
    ax.plot([33.5, 36], [3, 3], color=TEAL, ls='--', lw=1.8)
    ax.text(34.8, 6.2, '复核', size=9, color=TEAL, ha='center')
    ax.set_ylim(-13, 13)
    ax = panel(f, 0.56, 0.574, 0.387, 0.215, '示例 · 每帧内 10 个伺服子步的关节峰值  /  N·m')
    ruler(ax)
    ax.plot(log['time'], log['servo_peak_nm'], c=TEAL, lw=1.5)
    ax.axhline(3, ls='--', c=CORAL, lw=1.4)
    ax.set_ylim(0, 3.3)
    note(
        f,
        0.48,
        f'左侧入口、左起扫描：{run["frames_per_node"]} 帧/节点。31.5 s 决策，33.5 s 开始转向，35.14 s 触发制动。结束时航向 {run["end_heading_deg"]:+.2f}°，峰值张力 {run["peak_tension_n"]:.2f} N。',
        True,
    )
    data = [
        ('控制方案', '入口侧', '首扫', '终航向 / 陀螺估计', '终航向 / 仿真真值', '峰值 / N·m', '限矩 / s')
    ]
    for row in records('steering'):
        label = {'step': '2.6° 阶跃', 'ramp': '定时渐变', 'feedback': '航向反馈'}[row['turn']]
        data.append(
            [
                label,
                *['左' if row[k] == '1' else '右' for k in ('reference_side', 'first')],
                *[f'{float(row[k]):+.3f}°' for k in ('end_heading_deg', 'end_reference_heading_deg')],
                f'{float(row["peak_joint_nm"]):.3f}',
                f'{float(row["servo_cap_s"]):.3f}',
            ]
        )
    table(f, [0.053, 0.216, 0.322, 0.422, 0.585, 0.766, 0.891], data, 0.43, 0.0325)
    checks = load(OUT / 'system_checks.json')
    rec = checks['recover']
    note(
        f,
        0.152,
        '定时渐变在反向任务中仍偏左。改成以起始航向为基准，按陀螺反馈达到 ±3° 后制动；附加 8 s / 550 mm 截止条件。只做小角度复核。',
    )
    note(
        f,
        0.118,
        f'{len(checks)} 次闭环记录含窄缝、无源、干扰热斑、B09 丢帧和回撤。回撤例末端计长 {rec["end_payout_mm"]} mm，B02 里程估计 ({rec["end_xy_m"][0] * 1000:.0f}, {rec["end_xy_m"][1] * 1000:.0f}) mm；计长到位不证明已归位。',
    )
    note(
        f,
        0.084,
        '下一轮实物验证：独立标定四路气路的延迟与串气，检查弯曲时探头遮挡和局部气流，再做有盲标的非均匀流场复测。',
        True,
    )
    return f


def main():
    fonts()
    run = load(OUT / 'closed_loop.json')
    sensors = load(OUT / 'closed_loop.sensors.json')
    metadata = {
        'Title': '寻息 S1 · 变形阵列与多点感知研究 01',
        'Author': 'Xunxi S1 contributors',
        'CreationDate': None,
    }
    with (
        np.load(OUT / 'closed_loop.npz') as log,
        PdfPages(OUT / 'S1_DSA_report.pdf', metadata=metadata) as pdf,
    ):
        for index, fig in enumerate(
            [
                example(log, run, sensors),
                geometry(log, run, sensors),
                comparison(),
                ablations(),
                stress(log),
                control(log, run),
            ]
        ):
            if not index:
                fig.savefig(OUT / 'overview.png', dpi=132)
            pdf.savefig(fig, dpi=145)
            plt.close(fig)
    print('DSA/results/S1_DSA_report.pdf + overview.png')


if __name__ == '__main__':
    main()
