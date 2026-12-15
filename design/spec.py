# SPDX-License-Identifier: MIT
# Mechanical design: CERN-OHL-P-2.0 (see NOTICE.md).
"""寻息 S1 — millimetres, degrees. X points from snout towards tail, Z up.

The pose definitions here also drive the native FreeCAD expressions. No proxy
objects or auto-executing code are needed to move the saved model.
"""
from math import sin, cos, radians

SOURCE = 'https://github.com/khakhasshi/Xunxi-S1'
HARDWARE_LICENSE = 'CERN-OHL-P-2.0'
DESIGN_NOTICE = f'Xunxi S1 (c) 2026 khakhasshi and contributors | {HARDWARE_LICENSE} | {SOURCE} | See NOTICE.md'

PITCH = 104.0                 # pivot to pivot; body cassette length = pitch - 64
LAND = 32.0                   # distance from a shaft to the flat mounting face
NOSE = 164.0                  # nose to J01
TIP = 196.0                   # J15 to end of compliant fin
PATTERN = 'YPY' * 5           # Y = yaw (Z axis), P = pitch (local Y axis)
DRIVES = (2, 6, 10, 14)       # sealed belly drives for low-amplitude corridors
YAW_LIMIT = 38
PITCH_LIMIT = 28
N = len(PATTERN)
LENGTH = NOSE + (N - 1) * PITCH + TIP
assert 102 <= PITCH <= 132 and LAND == 32 and NOSE == 164 and TIP == 196

MODES = ['探路 · 抬首 S 弯', '直列 · 窄缝轮驱基准', '陆地 · 侧向行波',
         '浅水 · 渐增摆尾', '探孔 · 仰视', '手动 · 逐轴调节']
DEMO = [0, -38, -38, -38, -35, 38, 38, 38, 35, -38]
RAISE = 11.0
AMPLITUDE = 31.0

# HEX sRGB, metallic, roughness. A single palette for CAD and rendered views.
PALETTE = {
    'safety': ('FF9215', .17, .29), 'orange': ('FA5816', .21, .31),
    'signal': ('FFB72E', .18, .30), 'chalk': ('EFF5EF', .16, .28),
    'ink': ('172331', .36, .38), 'graphite': ('2B3B49', .48, .32),
    'titan': ('536673', .74, .28), 'steel': ('AABEC7', .82, .23),
    'alloy': ('788F9C', .67, .36), 'rubber': ('131C24', .0, .63),
    'tread': ('23303A', .01, .53), 'black': ('070D15', .10, .40),
    'aqua': ('1BC5C3', .32, .23), 'light': ('52F5E2', .12, .19),
    'lamp': ('E4FCFF', .03, .18), 'blue': ('065A8C', .49, .10),
    'lens': ('082F54', .60, .085), 'ge': ('513850', .67, .13),
    'ir': ('BA6447', .75, .12), 'gold': ('DEAC50', .77, .26),
    'pcb': ('11796B', .15, .36), 'foam': ('BECBD1', .0, .74),
    'fin': ('1D555E', .15, .41), 'hose': ('2BCDB3', .05, .41),
}


def motion_rows():
    """(type, zero-based yaw ordinal, display angle, water amplitude)."""
    k = 0
    for j, axis in enumerate(PATTERN, start=1):
        if axis == 'Y':
            yield axis, k, DEMO[k], 7 + 3 * k
            k += 1
        else:
            yield axis, -1, -RAISE if j == 2 else 0, 0


def angles(mode=0, phase=0., lift=RAISE, swing=AMPLITUDE, manual=()):
    lead = (56, 0, swing * 1.54 * cos(radians(phase + 18)),
            9 * cos(radians(phase + 20)), 0, 0)[mode]
    a = []
    for j, (kind, k, demo, water) in enumerate(motion_rows(), 1):
        if mode == 5 and manual:
            v = manual[j-1]
        elif kind == 'Y':
            v = (demo, 0, swing * sin(radians(phase - k*36)),
                 water * sin(radians(phase - k*40)), 0, 0)[mode]
        elif j == 2:
            v = (-lift, 0, 0, 0, -PITCH_LIMIT, 0)[mode]
        else:
            v = 0
        limit = YAW_LIMIT if kind == 'Y' else PITCH_LIMIT
        a.append(max(-limit, min(limit, v)))
    return lead, a


def poses(fc, mode=0, phase=0, **kwargs):
    """Forward kinematics. J02 supports the two raised anterior links."""
    V, R, T = fc.Vector, fc.Rotation, fc.Placement
    z, y = V(0, 0, 1), V(0, 1, 0)
    lead, a = angles(mode, phase, **kwargs)
    tilt = -a[1]
    rot = R(z, lead + a[0]) * R(y, tilt) * R(z, -a[0])
    p = [T(V(0, 0, PITCH*sin(radians(tilt))), rot)]
    for j, (axis, val) in enumerate(zip(PATTERN, a)):
        p.append(p[-1] * T(V(PITCH if j else 0, 0, 0), R(z if axis == 'Y' else y, val)))
    return p


def name(i):
    if i == 0:
        return 'H00'
    return ('T' if i == N else 'B') + f'{i:02d}'


def title(i):
    if i == 0:
        return '多模态嗅探头'
    if i == N:
        return '尾驱 · 垂直柔鳍与缆座'
    axes = {'Y': '偏航', 'P': '俯仰'}
    label='轮驱节' if i in DRIVES else '脊节'
    return f'{label} · {axes[PATTERN[i-1]]} → {axes[PATTERN[i]]}'
