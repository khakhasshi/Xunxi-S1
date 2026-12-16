# SPDX-License-Identifier: MIT
"""Chinese B2 engineering review. Use the checked-in QEMU, KiCad and SPICE evidence."""

import csv
import json
import os

import matplotlib as mpl

mpl.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from matplotlib import font_manager
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import Rectangle
from tools import HERE

OUT = HERE / 'results'
HW = HERE / 'hardware'
NAVY, INK, TEAL, BLUE, ORANGE, MUTED = '#102532', '#193949', '#087E78', '#275FAD', '#C15F09', '#547281'
PALE, GRID, WHITE = '#EEF5F6', '#CFDEE4', '#FFFFFF'


def load(file):
    return json.loads(file.read_text())


def fonts():
    if os.getenv('S1_CJK_FONT'):
        name = os.environ['S1_CJK_FONT']
        font_manager.fontManager.addfont(name)
        font = font_manager.FontProperties(fname=name).get_name()
    else:
        options = {p.name for p in font_manager.fontManager.ttflist}
        font = next(
            (
                s
                for s in ['Heiti SC', 'Noto Sans CJK SC', 'Microsoft YaHei', 'PingFang SC', 'SimHei']
                if s in options
            ),
            None,
        )
    if not font:
        raise ValueError('Set S1_CJK_FONT to a Chinese font file')
    mpl.rcParams.update(
        {
            'font.family': ['DejaVu Sans', font],
            'pdf.fonttype': 42,
            'font.size': 10,
            'text.color': INK,
            'axes.edgecolor': GRID,
            'xtick.color': MUTED,
            'ytick.color': MUTED,
            'axes.axisbelow': True,
        }
    )


def rect(f, x, y, w, h, c):
    f.add_artist(
        Rectangle((x, y), w, h, fill=True, edgecolor='none', facecolor=c, transform=f.transFigure, zorder=-2)
    )


def txt(f, x, y, s, size=11, c=INK, align='left'):
    f.text(x, y, s, ha=align, va='center', fontsize=size, color=c, linespacing=1.7)


def page(n, title, subtitle):
    f = plt.figure(figsize=(15, 10), facecolor=WHITE)
    rect(f, 0, 0.884, 1, 0.116, NAVY)
    rect(f, 0.04, 0.91, 0.005, 0.062, '#FFB446')
    txt(f, 0.06, 0.953, title, 23, WHITE)
    txt(f, 0.061, 0.911, subtitle, 10.7, '#CDDFE6')
    txt(f, 0.96, 0.951, '寻息 S1    /    B2', 17, WHITE, 'right')
    txt(f, 0.96, 0.91, f'BENCH   +   SIL      /      {n:02d}   —   04', 10, '#80DCCD', 'right')
    rect(f, 0.04, 0.056, 0.92, 0.0014, GRID)
    txt(
        f,
        0.04,
        0.028,
        '工程联调版     /     计算与合成信号来自仿真。实机性能、板卡电气指标及现场回收能力待测。',
        9.4,
        MUTED,
    )
    txt(f, 0.96, 0.028, 'Xunxi S1    ·    khakhasshi & contributors    /    CC BY 4.0', 9, MUTED, 'right')
    return f


def image(f, path, xywh):
    ax = f.add_axes(xywh)
    ax.imshow(plt.imread(path))
    ax.set_axis_off()


def panel(f, x, y, w, h, caption):
    ax = f.add_axes([x, y, w, h])
    txt(f, x - 0.02, y + h + 0.039, caption, 12.4, NAVY)
    ax.spines[['top', 'right']].set_visible(False)
    ax.grid(axis='y', color=GRID, lw=0.7)
    ax.tick_params(labelsize=9)
    return ax


def table(f, cols, rows, y, step):
    for i, fields in enumerate(rows):
        yy = y - i * step
        rect(f, 0.04, yy - step * 0.5, 0.92, step, TEAL if not i else PALE if i % 2 else WHITE)
        for x, s in zip(cols, fields, strict=True):
            txt(f, x, yy, s, 10.7, WHITE if i == 0 else INK)


def overview(r):
    f = page(
        1,
        '从地面控制站到 STM32：一次带缆演练',
        '控制指令 → USART1 → Cortex-M4F 固件 → 轮驱 / 卷盘 / 关节目标 → MuJoCo → 虚拟传感器',
    )
    txt(
        f,
        0.04,
        0.835,
        '控制程序在 QEMU 中执行 ARM 指令；机身通过轮地作用力前进，尾端承受随放缆长度变化的拉力。',
        14.2,
        NAVY,
    )
    image(f, OUT / 'station.png', [0.04, 0.262, 0.59, 0.529])
    for i, (title, body) in enumerate(
        [
            (
                '01   控制与通信',
                f'50 Hz 控制周期，CRC 和序号校验。\nQEMU 实测静默超时为 {r["link"]["watchdog_mcu_ms"]} ms。',
            ),
            ('02   无 GPS 航迹', 'B02 轮轴计数与 Z 轴角速度积分。\n绝对位置仅用于评估，不传给控制器。'),
            ('03   线索记录', '热斑给出方位，距离由操作者输入。\n保留坐标、时间、数值与当时的图像。'),
            ('04   断链与回收', '正常回收采用倒车和受控收缆。\n发生异常时锁定输出，排除故障后复位。'),
        ]
    ):
        y = 0.76 - i * 0.137
        txt(f, 0.665, y, title, 13.5, TEAL)
        txt(f, 0.666, y - 0.055, body, 11.1, INK)
    rect(f, 0.04, 0.082, 0.92, 0.138, PALE)
    for i, (label, val) in enumerate(
        [
            ('物理模型', '45 自由度'),
            ('标称电缆', '10 m'),
            ('任务状态记录', f'{r["mission"]["samples"]} 帧'),
            ('故障注入', str(len(r['link']['fault_cases'])) + ' 组'),
        ]
    ):
        x = 0.067 + i * 0.227
        txt(f, x, 0.176, label, 10.6, MUTED)
        txt(f, x, 0.123, val, 18, NAVY)
    return f


def electronics():
    drc = load(HW / 'review/drc.json')
    erc = load(HW / 'review/erc.json')
    assert not (drc['violations'] or drc['schematic_parity'] or drc['unconnected_items'])
    assert not any(s['violations'] for s in erc['sheets'])
    f = page(
        2,
        'B2 台架控制板与外部接口',
        'KiCad '
        + drc['kicad_version']
        + '   /   76 × 62 mm   ·   四层板   ·   STM32F405RGT6   ·   逻辑输入 5 V   ·   片上电平 3.3 V',
    )
    image(f, HW / 'review/S1_B2.png', [0.04, 0.377, 0.425, 0.466])
    txt(f, 0.496, 0.814, '板上逻辑与外部动力分开供电', 16, NAVY)
    for i, (label, detail) in enumerate(
        [
            (
                'J1 / J2',
                '5 V 经自恢复保险和 LDO 供电。24 V 仅接分压取样端。\n电流和张力输入需外部调理，不能直接接电桥。',
            ),
            (
                'J3 / J12',
                'SprintIR-R 采用 38400 波特率。短 I²C 总线连接\nSHT45 与 LSM6DSOX，分别提供温湿度与角速度。',
            ),
            (
                'J4 / J5',
                '20 kHz PWM 与方向、使能信号接外置电机桥。\nJ8 计长轮、J11 行走轮均按每转 1024 计数建模。',
            ),
            ('J6 / J7', 'J6 输出 15 个目标角，需另做关节网关。J7 接急停\n辅助触点、漏水、阀和泵的控制接口。'),
        ]
    ):
        y = 0.742 - i * 0.097
        txt(f, 0.496, y, label, 10.5, TEAL)
        txt(f, 0.59, y, detail, 10.2)
    txt(f, 0.04, 0.339, '从岸端到探头   /   逻辑图', 13.2, NAVY)
    for k, (name, desc) in enumerate(
        [
            ('岸端供电', '受限 24 V / 独立断动力'),
            ('复合尾缆', '电源双芯 / 两对差分信号'),
            ('末端分配', '24 V、12 V、5 V、3 V 分支'),
            ('传感与执行', '控制板、传感器、外部驱动'),
        ]
    ):
        x = 0.04 + k * 0.237
        rect(f, x, 0.204, 0.207, 0.098, PALE)
        txt(f, x + 0.103, 0.269, name, 12.3, TEAL, 'center')
        txt(f, x + 0.103, 0.231, desc, 9.6, INK, 'center')
        if k < 3:
            txt(f, x + 0.222, 0.254, '→', 18, MUTED, 'center')
    txt(
        f,
        0.04,
        0.157,
        'J9 的 USART1 通过外置 RS-422 收发器对接岸端。图像需单独高速通道。当前卷盘与控制板同址；分布式岸端驱动节点还需开发。',
        10.2,
    )
    txt(
        f,
        0.04,
        0.102,
        '检查结果：49 个元件、41 个已连接网络；ERC、DRC、未连接及原理图一致性检查均为 0 项。板级信号、电流、温升和带载运行待实测。',
        10.5,
        TEAL,
    )
    return f


def power_page():
    r = load(HW / 'reel/reel.json')
    f = page(
        3,
        '尾缆、卷盘与供电压降',
        'ngspice 47   /   24 V 母线，去回两根 22 AWG 导线，含接触电阻、回路电感、电容和测量滤波；算例为输入电流阶跃。',
    )
    image(f, HW / 'reel/S1_B2_reel.png', [0.04, 0.447, 0.426, 0.382])
    ax = panel(f, 0.54, 0.504, 0.409, 0.274, '末端电压  /  V     ·     负载阶跃')
    with (OUT / 'power.csv').open() as fp:
        rows = list(csv.DictReader(fp))
    with (OUT / 'transients.csv').open() as fp:
        traces = list(csv.DictReader(fp))
    names = ['短缆', '标称', '热态', '过载', '长缆']
    c = [MUTED, TEAL, BLUE, ORANGE, '#943B51']
    table_rows = [
        ('算例', '长度 (m)', '线温 (°C)', '峰值 (A)', '最低电压 (V)', '线损峰值 (W)', '送入 MCU 后的结果')
    ]
    for i, s in enumerate(rows):
        data = [row for row in traces if row['case'] == s['case']]
        ax.plot(
            [float(q['time_ms']) for q in data],
            [float(q['bus_v']) for q in data],
            color=c[i],
            lw=1.65,
            label=names[i],
        )
        alarms = ('欠压' if s['low_voltage'] == 'True' else '') + (
            '、过流' if s['overcurrent'] == 'True' else ''
        )
        table_rows.append(
            (
                names[i],
                s['length_m'],
                s['temp_c'],
                s['step_a'],
                f'{float(s["min_v"]):.2f}',
                s['loss_w'],
                alarms or '未触发',
            )
        )
    ax.axhline(20.5, color='#B8591B', ls='--', lw=1)
    ax.set(xlim=(0, 85), ylim=(19, 24.5))
    ax.set_xticks([0, 20, 40, 60, 85], ['0', '20', '40', '60', '85 ms'])
    ax.legend(loc='lower right', frameon=False, ncol=3, fontsize=8)
    txt(
        f,
        0.041,
        0.448,
        f'卷盘 {r["features"]} 个特征，STEP 回读 {r["step_solids"]} 个实体。10 m 分两层，外层中心半径 {r["full_radius_mm"]} mm。计长轮分辨率 {r["capstan_mm_per_count"]:.3f} mm/计数。',
        10.5,
    )
    table(f, [0.06, 0.163, 0.286, 0.4, 0.515, 0.651, 0.80], table_rows, 0.388, 0.042)
    txt(
        f,
        0.04,
        0.099,
        '卷筒旋转时，未放出的导体仍在回路内。20.5 V 是台架保护设定。此处没有建模完整 15 轴用电、开关噪声、温升和旋转接头寿命。',
        10.3,
        MUTED,
    )
    return f


def motion(r):
    read = lambda name: np.genfromtxt(OUT / (name + '.csv'), names=True, delimiter=',', encoding='utf-8')
    a = read('mission')
    t = a['ms'] / 1000
    f = page(
        4,
        '任务记录与故障复核',
        'MuJoCo + QEMU    /    热靶、气体、温湿度和背景声级均为合成信号；里程计与仿真参考坐标独立记录。',
    )
    x = panel(f, 0.075, 0.56, 0.39, 0.21, '直线任务    /    前进量与放缆长度 (m)')
    x.plot(t, a['reference_x_m'], color=BLUE, lw=2.5, label='参考')
    x.plot(t, a['x_mm'] * 0.001, color=TEAL, lw=1.6, ls='--', label='估计')
    x.plot(t, a['payout_mm'] * 0.001, color=ORANGE, lw=1.3, label='放缆')
    x.set(xlim=(0, t[-1]), ylim=(-0.05, 0.68), xlabel='时间 (s)')
    x.legend(loc='upper right', frameon=False, fontsize=9)
    ax = panel(f, 0.555, 0.56, 0.394, 0.21, '卡盘试验    /    张力 (N)')
    j = read('jam')
    u = j['ms'] / 1000
    ax.plot(u, j['pull_cn'] / 100, lw=2, color=ORANGE)
    ax.axvline(2.22, color=MUTED, ls='--', lw=1)
    ax.set(xlim=(0, 2.65), ylim=(0, 3.7), xlabel='时间 (s)')
    ax.annotate(
        '编码器无响应，故障锁定',
        xy=(u[-1], j['pull_cn'][-1] / 100),
        xytext=(0.31, 2.8),
        color=ORANGE,
        arrowprops={'arrowstyle': '->', 'color': ORANGE},
    )
    fields = [('工况', '采样时长 (s)', '最大前进量 (m)', '最大平面误差 (mm)', '最大张力 (N)', '末帧状态')]
    for key, name, msg in [
        ('mission', '探查回收', '到位 / 输出归零'),
        ('curve', '转向', '行进取样结束'),
        ('wave', '辅助侧摆', '行进取样结束'),
        ('jam', '卷盘卡滞', '锁定 / 输出归零'),
    ]:
        q = r[key]
        fields.append(
            (
                name,
                f'{q["samples"] * r["dt_s"]:.2f}',
                f'{q["max_forward_mm"] / 1000:.3f}',
                f'{q["max_odom_error_mm"]:.2f}',
                f'{q["max_tension_n"]:.2f}',
                msg,
            )
        )
    table(f, [0.056, 0.185, 0.35, 0.51, 0.684, 0.81], fields, 0.428, 0.044)
    mark = load(OUT / 'mark.json')
    txt(
        f,
        0.045,
        0.183,
        f'模拟热靶：相机提取水平角 {mark["bearing"]:.2f}°，外部给定距离 {mark["manual_range_m"]:.2f} m，估算相对位置 ({mark["x"]:.3f}, {mark["y"]:.3f}) m。该误差依赖给定距离，不代表实机定位精度。',
        10.7,
    )
    txt(
        f,
        0.045,
        0.135,
        '卷盘卡滞时，即使张力未到 6 N，持续 260 ms 的计长轮异常也会触发停机。触发后，MCU 拒绝直接再启动，需解除异常、清除锁定、重新使能。',
        10.7,
    )
    txt(
        f,
        0.045,
        0.088,
        '下一步：用真实的编码器、参考气样、负载、卷盘和目标物填写 bench_acceptance.csv，再校正漂移、动态绳力及电气预算。',
        10.7,
        TEAL,
    )
    return f


if __name__ == '__main__':
    fonts()
    results = load(OUT / 'verification.json')
    with PdfPages(
        OUT / 'S1_B2_report.pdf',
        metadata={'Title': '寻息 S1 · B2 嵌入式联调', 'Author': 'Xunxi S1 contributors'},
    ) as pdf:
        for sheet in [overview(results), electronics(), power_page(), motion(results)]:
            pdf.savefig(sheet, dpi=150)
            plt.close(sheet)
