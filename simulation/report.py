# SPDX-License-Identifier: MIT
"""Generate the Chinese analysis sheets directly from the MuJoCo trial logs."""

import json
import os

import matplotlib as mpl

mpl.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from land import YAW
from matplotlib import font_manager as fonts
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import Rectangle
from model import DRIVES, JOINT_TORQUE, SPINE
from run import RESULTS

NAVY, INK, MUTED = '#102938', '#193949', '#496776'
TEAL, BLUE, AMBER = '#007F7B', '#245FAC', '#B95704'
GRID, PALE, PAPER = '#D6E3E8', '#F0F5F7', '#FFFFFF'
GAITS = [('straight', '直列轮驱', AMBER), ('wave', '纯侧摆', BLUE), ('land', '轮驱辅助侧摆', TEAL)]


def configure():
    if os.environ.get('S1_CJK_FONT'):
        path = os.environ['S1_CJK_FONT']
        fonts.fontManager.addfont(path)
        chinese = fonts.FontProperties(fname=path).get_name()
    else:
        installed = {font.name for font in fonts.fontManager.ttflist}
        names = (
            'Heiti SC',
            'Noto Sans CJK SC',
            'Source Han Sans SC',
            'Microsoft YaHei',
            'PingFang SC',
            'Hiragino Sans GB',
            'SimHei',
            'Arial Unicode MS',
        )
        chinese = next((name for name in names if name in installed), None)
        if not chinese:
            raise ValueError('Set S1_CJK_FONT to a Chinese font file')
    mpl.rcParams.update(
        {
            'font.family': ['DejaVu Sans', chinese],
            'font.size': 10,
            'pdf.fonttype': 42,
            'text.color': INK,
            'axes.edgecolor': GRID,
            'axes.labelcolor': MUTED,
            'xtick.color': MUTED,
            'ytick.color': MUTED,
            'xtick.labelsize': 9,
            'ytick.labelsize': 9,
            'axes.axisbelow': True,
        }
    )


def text(fig, x, y, value, size=11, color=INK, align='left'):
    fig.text(x, y, value, va='center', ha=align, color=color, fontsize=size)


def block(fig, x, y, w, h, color):
    fig.add_artist(Rectangle((x, y), w, h, transform=fig.transFigure, lw=0, facecolor=color, zorder=-1))


def page(meta, index, title, subtitle):
    fig = plt.figure(figsize=(15, 10), facecolor=PAPER)
    block(fig, 0, 0.886, 1, 0.114, NAVY)
    block(fig, 0.044, 0.912, 0.005, 0.061, '#FFAE32')
    text(fig, 0.065, 0.956, title, 23, PAPER)
    text(fig, 0.066, 0.912, subtitle, 10.5, '#D1E3EA')
    text(fig, 0.954, 0.952, '寻息 S1   /   陆地动力学', 15, PAPER, 'right')
    text(fig, 0.954, 0.912, f'MuJoCo {meta["mujoco"]}     •     0{index} / 04', 10, '#83E4D8', 'right')
    block(fig, 0.044, 0.052, 0.912, 0.0013, GRID)
    text(
        fig,
        0.044,
        0.027,
        '水平硬地模型   /   质量、摩擦、传动与轮胎柔度为假设值。结果用于比较步态，未经过样机标定。',
        9.3,
        MUTED,
    )
    text(fig, 0.956, 0.027, 'Xunxi S1   ·   khakhasshi & contributors   /   CC BY 4.0', 9.1, MUTED, 'right')
    return fig


def table(fig, centers, labels, rows, y, height, size):
    for n, (color, fields) in enumerate([(MUTED, labels), *rows]):
        row_y = y - n * height
        block(
            fig, 0.044, row_y - height / 2, 0.912, height, GRID if n == 0 else (PALE if n % 2 == 0 else PAPER)
        )
        if n:
            block(fig, 0.044, row_y - height * 0.32, 0.005, height * 0.64, color)
        for k, (x, value) in enumerate(zip(centers, fields, strict=True)):
            text(
                fig,
                x,
                row_y,
                value,
                size if n else size - 0.9,
                color if not k or not n else INK,
                'center' if k else 'left',
            )
    block(fig, 0.044, y - (len(rows) + 0.5) * height, 0.912, 0.0012, GRID)


def plot_area(fig, x, y, w, h, title):
    text(fig, x - 0.014, y + h + 0.036, title, 12.8, NAVY)
    ax = fig.add_axes([x, y, w, h])
    ax.spines[['top', 'right']].set_visible(False)
    ax.grid(axis='y', color=GRID, lw=0.7)
    ax.tick_params(length=2.5, pad=4)
    return ax


def time_scale(ax, begin, end):
    ticks = [begin, *(t for t in (8, 15, 22) if begin < t < end), end]
    ax.set_xlim(begin, end)
    ax.set_xticks(ticks, [f'{t:g}' for t in ticks[:-1]] + [f'{end:g} s'])
    if begin == 0:
        ax.axvspan(begin, 8, color=PALE, zorder=-1)
    for t in ticks[1:-1]:
        ax.axvline(t, lw=0.8, color=GRID, ls='--')


def overview(meta, data):
    trials = meta['trials']
    r, straight = trials['land'], trials['straight']
    fig = page(
        meta,
        1,
        '普通硬地上的三种行进姿态',
        f'Rev A 整蛇   /   直列全长 1.816 m   ·   估算质量 {r["mass_kg"]:.3f} kg   ·   '
        f'{meta["bodies_excluding_world"]} 个运动刚体   ·   {meta["nv"]} 自由度   ·   轮地摩擦系数 {r["mu"]:.2f}',
    )
    ratio = r['corridor_m'] / straight['corridor_m']
    text(fig, 0.044, 0.845, '这三种姿态中，直列轮驱前进最快，每米所需的机械正功最少。', 15.4, NAVY)
    text(fig, 0.956, 0.845, '同一观测段   /   8–29 s   ·   3 个完整周期', 10.4, MUTED, 'right')
    rows = []
    for key, label, color in GAITS:
        t = trials[key]
        y = t['max_offset_m'] * 1000
        rows.append(
            (
                color,
                (
                    label,
                    f'{t["vx_m_s"]:.4f}',
                    f'{t["dx_m"]:.3f}',
                    '< 0.1' if y < 0.1 else f'{y:.1f}',
                    f'{t["corridor_m"] * 1000:.0f}',
                    f'{t["drive_slip_m_s"] * 1000:.2f}',
                    f'{t["positive_j_per_m"]:.2f}',
                ),
            )
        )
    table(
        fig,
        [0.063, 0.259, 0.387, 0.514, 0.65, 0.781, 0.906],
        (
            '行进姿态',
            '前向均速 (m/s)',
            '前进量 (m)',
            '最大偏距 (mm)',
            '扫掠宽度 (mm)',
            '纵向滑移 (mm/s)',
            '正功 (J/m)',
        ),
        rows,
        0.79,
        0.044,
        11.9,
    )
    text(
        fig,
        0.044,
        0.604,
        '偏距取质心到目标线的最大距离；扫掠宽度按整蛇外廓估算。纵向滑移取四个驱动轮站的载荷加权绝对速度，纯侧摆时轮轴自由滚动。',
        10.1,
        MUTED,
    )
    vx = plot_area(fig, 0.075, 0.333, 0.397, 0.178, '质心前向速度  /  m/s     ·     过去 0.2 s 均值')
    cy = plot_area(fig, 0.555, 0.333, 0.397, 0.178, '质心横向位置  /  mm     ·     目标线 Y = 0')
    for ax in (vx, cy):
        time_scale(ax, 0, r['duration_s'])
    vx.set(ylim=(-0.009, 0.24), yticks=[0, 0.05, 0.10, 0.15, 0.20])
    cy.set(ylim=(-80, 80), yticks=[-80, -40, 0, 40, 80])
    for key, label, color in GAITS:
        a = data[key]
        t, p = a['t'], a['com']
        vx.plot(t, a['vx_200ms'], color=color, lw=1.8)
        cy.plot(t, p[:, 1] * 1000, color=color, lw=1.8)
    text(fig, 0.044, 0.266, '轮驱辅助侧摆   /   俯视图，X 从第 8 秒的质心位置起算', 13.5, NAVY)
    text(
        fig,
        0.956,
        0.266,
        f'橙点标出主动轮站，绿色为质心轨迹。整蛇扫掠宽度约为直列的 {ratio:.1f} 倍。',
        10.5,
        MUTED,
        'right',
    )
    a = data['land']
    start = round(r['from_s'] * meta['log_hz'])
    origin = a['com'][start, 0]
    ax = fig.add_axes([0.075, 0.094, 0.877, 0.142])
    ax.set_aspect('equal')
    ax.set(xlim=(-1, 5.07), ylim=(-0.31, 0.348), yticks=[-0.2, 0, 0.2])
    ax.tick_params(length=0, pad=4)
    ax.spines[:].set_visible(False)
    ax.grid(axis='x', color=GRID, lw=0.7)
    ax.axhline(0, color=MUTED, ls=(0, (6, 5)), lw=0.7)
    env = a['envelope'][start:-1]
    ax.axhspan(env[:, 0].min(), env[:, 1].max(), color=PALE, zorder=-1)
    for i in (start, (start + len(a['t']) - 1) // 2, len(a['t']) - 1):
        line = np.vstack([a['nose'][i], a['links'][i, 1:], a['tail'][i]])
        line[:, 0] -= origin
        stations = 0.5 * (line[1:-1] + line[2:])
        drives = stations[np.array(DRIVES) - 1]
        ax.plot(line[:, 0], line[:, 1], color=NAVY, lw=6, solid_capstyle='round')
        ax.scatter(drives[:, 0], drives[:, 1], color='#FFB349', s=22, lw=0, zorder=3)
        ax.text(
            a['com'][i, 0] - origin, 0.30, f'{a["t"][i]:g} s', size=8.5, color=INK, ha='center', va='center'
        )
    ax.plot(a['com'][start:, 0] - origin, a['com'][start:, 1], color=TEAL, lw=2.1)
    ax.set_xticks(range(5), ['0', '1', '2', '3', '4 m'])
    ax.set_yticklabels(['−0.2', '0', '0.2 m'])
    return fig


def response(meta, data):
    r, a = meta['trials']['land'], data['land']
    start = round(r['from_s'] * meta['log_hz'])
    window = slice(start, -1)
    t = a['t'][window]
    peak = np.max(np.abs(a['tau'][window, : len(SPINE)]), axis=0)
    j = int(peak.argmax())
    fig = page(
        meta,
        2,
        '轮驱辅助侧摆：关节跟踪与轮地载荷',
        f'偏航摆幅 {r["swing_deg"]:g}°   ·   周期 {r["period_s"]:g} s   ·   相邻偏航轴相位差 36°   ·   '
        f'轮缘空载指令 {r["speed_m_s"]:.2f} m/s   ·   航向修正限幅 ±3°',
    )
    for k, (label, value) in enumerate(
        [
            ('偏航跟踪均方根误差', f'{r["yaw_rms_deg"]:.2f}°'),
            ('俯仰跟踪均方根误差', f'{r["pitch_rms_deg"]:.2f}°'),
            ('机身最大侧倾角', f'{r["max_roll_deg"]:.3f}°'),
            ('主动轮站承重占比', f'{r["driven_load_pct"]:.1f}%'),
        ]
    ):
        x = 0.045 + k * 0.235
        text(fig, x, 0.842, label, 10.5, MUTED)
        text(fig, x, 0.792, value, 21, TEAL)
    yaw = plot_area(fig, 0.075, 0.474, 0.354, 0.21, '从头到尾的偏航行波  /  °')
    yaw.grid(False)
    cmap = LinearSegmentedColormap.from_list('yaw', [BLUE, '#F8FAFA', '#D2690F'])
    q = np.degrees(a['q'][window, : len(SPINE)])
    img = yaw.imshow(
        q[:, YAW].T,
        extent=(r['from_s'], r['duration_s'], YAW.sum() - 0.5, -0.5),
        cmap=cmap,
        vmin=-25,
        vmax=25,
        aspect='auto',
        interpolation='nearest',
    )
    yaw.set_yticks(np.arange(YAW.sum()), np.array(SPINE)[YAW])
    fig.colorbar(img, cax=fig.add_axes([0.443, 0.474, 0.009, 0.21]), ticks=[-25, 0, 25])
    angle = plot_area(fig, 0.555, 0.474, 0.397, 0.21, f'{SPINE[j]} 角度  /  °')
    for ax in (yaw, angle):
        time_scale(ax, r['from_s'], r['duration_s'])
    angle.plot(t, q[:, j], color=TEAL, lw=2, label='仿真')
    angle.plot(t, np.degrees(a['target'][window, j]), color=AMBER, ls=(0, (5, 3)), lw=1.4, label='目标')
    angle.set(ylim=(-30, 30), yticks=[-30, -15, 0, 15, 30])
    angle.legend(loc='lower right', bbox_to_anchor=(1, 1.06), ncol=2, frameon=False, borderaxespad=0)
    text(
        fig,
        0.044,
        0.406,
        f'鼻端横向峰峰值 {r["nose_y_pp_m"] * 1000:.0f} mm，质心为 {r["com_y_pp_m"] * 1000:.0f} mm。'
        f'观测起点与终点的净横移仅 {r["dy_m"] * 1000:+.1f} mm，途中最大偏距为 {r["max_offset_m"] * 1000:.1f} mm。',
        11,
        INK,
    )
    torque = plot_area(fig, 0.075, 0.155, 0.397, 0.174, '8–29 s 内各关节峰值转矩  /  N·m')
    ids = np.arange(1, len(SPINE) + 1)
    torque.bar(ids, peak, color=np.where(YAW, TEAL, BLUE), width=0.68)
    torque.set_xticks(ids, [n[1:] for n in SPINE])
    torque.axhline(JOINT_TORQUE, color=AMBER, ls='--', lw=1.2)
    torque.set(xlim=(0.35, len(SPINE) + 0.65), ylim=(0, JOINT_TORQUE * 1.08), yticks=[0, 1, 2, 3])
    torque.text(j + 1, peak[j] + 0.1, f'{peak[j]:.2f}', ha='center', color=TEAL)
    axes = plot_area(fig, 0.555, 0.155, 0.397, 0.174, '各轮站平均法向载荷与最小、最大值  /  N')
    loads = a['loads'][window, 1:-1]
    ids = np.arange(1, loads.shape[1] + 1)
    avg = loads.mean(axis=0)
    axes.bar(ids, avg, color=np.where(np.isin(ids, DRIVES), '#E58C2E', '#80A0B1'), width=0.68)
    axes.errorbar(
        ids,
        avg,
        yerr=(avg - loads.min(axis=0), loads.max(axis=0) - avg),
        fmt='none',
        ecolor=NAVY,
        capsize=2.5,
        elinewidth=1,
    )
    axes.set_xticks(ids, [f'{i:02d}' for i in ids])
    axes.set(xlim=(0.35, len(ids) + 0.65), ylim=(0, 14), yticks=[0, 3, 6, 9, 12])
    text(fig, 0.06, 0.092, f'J01–J15    绿色为偏航，蓝色为俯仰。虚线为上限 {JOINT_TORQUE:g} N·m。', 10, MUTED)
    text(
        fig,
        0.54,
        0.092,
        f'B01–B14    橙色为主动轮站。全机平均支承力 {r["mean_support_n"]:.2f} N。',
        10,
        MUTED,
    )
    return fig


def startup(meta, data):
    trials = meta['trials']
    base, staged = trials['land'], trials['staged']
    fig = page(
        meta,
        3,
        '辅助侧摆起步：轮轴先提速，摆幅从头到尾依次增大',
        '1–8 s 起步段   /   保持相同摆幅、相位差、轮缘指令终值、俯仰配平和转矩上限，只改变启动时序',
    )
    text(
        fig,
        0.044,
        0.845,
        f'分段起步使关节触及限矩的累计时间从 {base["startup_joint_capped_s"]:.2f} s 降至 '
        f'{staged["startup_joint_capped_s"]:.2f} s。',
        15.4,
        NAVY,
    )
    modes = [
        ('land', '同步渐入', TEAL),
        ('wheel_lead', '轮轴先提速', BLUE),
        ('staged', '轮轴提速＋分段侧摆', AMBER),
    ]
    rows = []
    for key, label, color in modes:
        r = trials[key]
        rows.append(
            (
                color,
                (
                    label,
                    f'{r["wheel_ramp"] * r["period_s"]:.2f}',
                    f'{r["yaw_spread"] * r["period_s"]:.2f}',
                    f'{r["startup_peak_joint_nm"]:.2f}',
                    f'{r["startup_peak_drive_nm"] * 1000:.1f}',
                    f'{r["startup_joint_capped_s"]:.3f}',
                    f'{r["startup_drive_capped_s"]:.3f}',
                ),
            )
        )
    table(
        fig,
        [0.063, 0.275, 0.405, 0.53, 0.661, 0.79, 0.903],
        (
            '起步时序',
            '轮速渐增 (s)',
            '首尾错开 (s)',
            '关节峰值 (N·m)',
            '轮轴峰值 (mN·m)',
            '关节限矩 (s)',
            '轮轴限矩 (s)',
        ),
        rows,
        0.79,
        0.044,
        11.5,
    )
    text(
        fig,
        0.044,
        0.602,
        '限矩时间按 500 Hz 控制记录累计，同一时刻有多个轴触限只计一次。关节限矩 3 N·m，主动轮轴限矩 48 mN·m。',
        10.4,
        MUTED,
    )
    effort = plot_area(fig, 0.075, 0.307, 0.397, 0.195, '同一时刻 15 个关节中最大的绝对转矩  /  N·m')
    speed = plot_area(fig, 0.555, 0.307, 0.397, 0.195, '质心前向速度  /  m/s     ·     过去 0.2 s 均值')
    for ax in (effort, speed):
        ax.set_xlim(1, 8)
        ax.set_xticks(range(1, 9), [str(i) for i in range(1, 8)] + ['8 s'])
    effort.set(ylim=(0, 3.25), yticks=[0, 1, 2, 3])
    speed.set(ylim=(-0.01, 0.24), yticks=[0, 0.05, 0.10, 0.15, 0.20])
    i = round(base['settle_s'] * meta['log_hz'])
    j = round(base['from_s'] * meta['log_hz'])
    errors = []
    for key, label, color in (modes[0], modes[2]):
        a = data[key]
        t = a['t'][i:j]
        effort.plot(t, abs(a['tau'][i:j, : len(SPINE)]).max(axis=1), color=color, lw=1.8, label=label)
        speed.plot(t, a['vx_200ms'][i:j], color=color, lw=1.8)
        err = (a['q'][i:j, : len(SPINE)] - a['target'][i:j])[:, YAW]
        errors.append(np.degrees(abs(err).max()))
    effort.legend(loc='lower right', fontsize=9, frameon=False, handlelength=2.8)
    text(fig, 0.044, 0.239, '分段起步的设置', 12.5, TEAL)
    text(
        fig,
        0.185,
        0.239,
        '轮缘指令用 3.5 s 增至 0.22 m/s。10 个偏航轴从头到尾依次启动摆幅渐入，首尾相隔 1.75 s，每轴用 5.25 s 达到满摆幅。',
        10.5,
    )
    text(fig, 0.044, 0.181, '跟踪效果', 12.5, TEAL)
    text(
        fig,
        0.185,
        0.181,
        f'起步段的最大偏航角跟踪误差从 {errors[0]:.1f}° 降至 {errors[1]:.1f}°。以上曲线及误差使用 100 Hz 状态记录。',
        10.5,
    )
    block(fig, 0.044, 0.078, 0.912, 0.065, PALE)
    text(
        fig,
        0.058,
        0.110,
        f'进入 8–29 s 观测段后，分段起步组前向均速 {staged["vx_m_s"]:.4f} m/s，质心最大偏距 {staged["max_offset_m"] * 1000:.1f} mm，'
        f'关节峰值 {staged["max_joint_nm"]:.2f} N·m。用 viewer.py 的 5 键查看该工况。',
        10.8,
    )
    return fig


def diagnostics(meta):
    trials, check = meta['trials'], meta['checks']
    r = trials['land']
    fig = page(
        meta,
        4,
        '控制对照与数值复核',
        f'重力 9.81 m/s²   ·   积分步长 {r["dt"] * 1000:g} ms   ·   力矩控制 {meta["control_hz"]:g} Hz   ·   '
        f'状态记录 {meta["log_hz"]:g} Hz   ·   自由基座，无外加推进力',
    )
    text(
        fig,
        0.044,
        0.841,
        '各工况都从静止出发。统计从启动周期结束时开始，快速行波的观测时间较短。',
        13.7,
        NAVY,
    )
    variants = [
        ('land', '辅助侧摆基准'),
        ('open_loop', '关闭航向修正'),
        ('untrimmed', '取消俯仰配平'),
        ('mu045', '摩擦系数 0.45'),
        ('mu090', '摩擦系数 0.90'),
        ('half_step', '步长 0.5 ms'),
        ('fast_wave', '快速纯侧摆'),
        ('fast_mismatch', '快摆配低轮速'),
        ('idle', '静置保持'),
    ]
    rows = []
    for key, label in variants:
        t = trials[key]
        color = AMBER if key.startswith('fast') else TEAL if key in ('land', 'half_step') else INK
        course = '—' if t['course_deg'] is None else f'{t["course_deg"]:+.2f}'
        rows.append(
            (
                color,
                (
                    label,
                    f'{t["steady_s"]:.1f}',
                    f'{t["vx_m_s"]:z.4f}',
                    f'{t["dy_m"] * 1000:+.1f}',
                    course,
                    f'{t["yaw_rms_deg"]:.2f}',
                    f'{t["max_joint_nm"]:.2f}',
                    f'{t["drive_slip_m_s"] * 1000:.2f}',
                    f'{t["drive_limit_pct"]:.2f}',
                ),
            )
        )
    table(
        fig,
        [0.062, 0.226, 0.313, 0.412, 0.50, 0.60, 0.710, 0.815, 0.913],
        (
            '工况',
            '时长 (s)',
            '前速 (m/s)',
            '净横移 (mm)',
            '航迹角 (°)',
            '偏航 RMS (°)',
            '峰值 (N·m)',
            '纵滑 (mm/s)',
            '轮轴限矩 (%)',
        ),
        rows,
        0.788,
        0.0375,
        10.8,
    )
    text(
        fig,
        0.044,
        0.402,
        '航迹角由质心净位移相对 +X 的夹角给出。峰值取脊柱最大绝对转矩，轮轴限矩比例按四轴全部采样点统计。',
        9.9,
        MUTED,
    )
    a, b, c = trials['open_loop'], trials['untrimmed'], trials['fast_mismatch']
    notes = [
        (
            '航向修正',
            f'关闭修正后，质心最大偏距从 {r["max_offset_m"] * 1000:.0f} 增至 {a["max_offset_m"] * 1000:.0f} mm。修正使用仿真中的绝对位置和机身首尾方向。',
        ),
        (
            '俯仰配平',
            f'配平让前部 B02 平均载荷由 {b["B02_load_n"]:.2f} 增至 {r["B02_load_n"]:.2f} N，峰值关节转矩由 {b["max_joint_nm"]:.2f} 降至 {r["max_joint_nm"]:.2f} N·m。',
        ),
        (
            '轮速失配',
            f'快速组为 {c["swing_deg"]:g}°、{c["period_s"]:g} s，无修正、无配平。加入 {c["speed_m_s"]:.2f} m/s 轮缘指令后轮轴持续制动，偏航误差升至 {c["yaw_rms_deg"]:.2f}°。',
        ),
        (
            '步长复核',
            f'减半步长后，前向均速变化 {100 * check["step_speed_relative_difference"]:.3f}%，四主动轴平均载荷的最大差值为 {check["step_max_drive_load_difference_n"]:.4f} N。',
        ),
        (
            '接触检查',
            f'全组最大接触压入量 {check["max_penetration_mm"]:.3f} mm，平均支承力相对重力的最大偏差 {check["max_mean_support_relative_error"] * 100:.3f}%。静置漂移 < 0.001 mm。',
        ),
    ]
    for i, (heading, detail) in enumerate(notes):
        y = 0.348 - 0.047 * i
        text(fig, 0.046, y, heading, 11.2, TEAL)
        text(fig, 0.138, y, detail, 10.6, INK)
    block(fig, 0.044, 0.068, 0.912, 0.054, PALE)
    text(
        fig,
        0.058,
        0.095,
        '边界条件   /   无尾缆拖曳、无障碍物、无坡度；用 B1 传动参数估算执行器能力。功耗、回驱阻力与地面适应性需要实机测试。',
        10.5,
        NAVY,
    )
    return fig


def main():
    configure()
    meta = json.loads((RESULTS / 'suite.json').read_text())
    data = {}
    for name in [key for key, _, _ in GAITS] + ['staged']:
        with np.load(RESULTS / (name + '.npz')) as log:
            data[name] = (
                dict(log) if name in ('land', 'staged') else {k: log[k] for k in ('t', 'com', 'vx_200ms')}
            )
        a, r = data[name], meta['trials'][name]
        first = round(r['from_s'] * meta['log_hz'])
        displacement = a['com'][-1, :2] - a['com'][first, :2]
        np.testing.assert_allclose(displacement, [r['dx_m'], r['dy_m']], atol=1e-8)
    dest = RESULTS / 'S1_land_report.pdf'
    with PdfPages(
        dest,
        metadata={'Title': '寻息 S1 · 普通硬地行进仿真', 'Author': 'khakhasshi and Xunxi S1 contributors'},
    ) as out:
        for i, fig in enumerate(
            (overview(meta, data), response(meta, data), startup(meta, data), diagnostics(meta))
        ):
            out.savefig(fig, dpi=200)
            if i == 0:
                fig.savefig(RESULTS / 'overview.png', dpi=144)
            plt.close(fig)
    print(f'{dest.name}: four analysis sheets and overview.png')


if __name__ == '__main__':
    main()
