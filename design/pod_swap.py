# SPDX-License-Identifier: MIT
# Mechanical interfaces: CERN-OHL-P-2.0
"""Build the keyed, vertical lift-out payload and its two passive base stations."""

import FreeCAD as App
import FreeCADGui as Gui
import Part
import json
import csv
import os
import sys
import traceback

from array_pod import OUT as POD, make, passage
from check import clashes
from parts import Kit, R, T, V, Y, Z, block, body, cyl, key, module, moved
from spec import DRIVES, PALETTE, PATTERN, PITCH, PITCH_LIMIT, YAW_LIMIT

OUT = POD.parent / 'swap'


def interface():
    kept, original, _ = make()
    lid = [p for p in original if p.code not in ('S22', 'S24', 'S25')]
    base = [p for p in kept if p.code != 'B04']
    screws = [p for p in kept if p.code == 'B04']
    dock, plug = Kit(), Kit()
    xs = [43.75 + 1.5 * i for i in range(12)]
    # Asymmetric key is taller than the contacts: alignment precedes engagement.
    socket = block(41.5, 62.5, -4, 4, -10.4, -4, 0.65, 'z')
    pocket = block(42.3, 61.7, -2.8, 2.8, -8.8, -3.8, 0.35, 'z')
    boss = cyl(0.90, -8.8, -4.6, 44, -1.65)
    dock.add(
        'M01',
        '基座 · 单向键槽',
        'graphite',
        socket.cut(pocket).fuse(boss),
        '基板安装；额定载流、绝缘和接触压力待选型。',
        'base',
    )
    dock.add(
        'M02',
        '基座 · 12 个弹簧接点占位',
        'gold',
        [cyl(0.39, -8.8, -7.6, x, 0.55) for x in xs],
        '1.5 mm 节距；示意压缩态端面。',
        'base',
        12,
    )
    tongue = block(42.55, 61.45, -2.55, 2.55, -7.6, -3.3, 0.4, 'z')
    tongue = tongue.cut(cyl(1.10, -8, -4.3, 44, -1.65))
    holes = [cyl(0.46, -8, -7.24, x, 0.55) for x in xs]
    shoulder = block(41, 63, -4.2, 4.2, -3.3, -0.5, 0.65, 'z')
    plug.add(
        'M03',
        '载荷 · 浮动插头包络',
        'ink',
        tongue.cut(holes).fuse(shoulder),
        '反向时定位柱先顶住无孔端；直提断开，未建弹性浮动件。',
        'lid',
    )
    plug.add(
        'M04',
        '载荷 · 接触片占位',
        'gold',
        [cyl(0.45, -7.6, -7.24, x, 0.55) for x in xs],
        '与弹簧端面配合，非供应商连接器。',
        'lid',
        12,
    )
    mast = block(38, 40.8, -2, 2, -2.5, 32.8).fuse(block(38, 42, -2, 2, -2.5, -0.5))
    foam = next(p for p in lid if p.code == 'S23')
    lid.remove(foam)
    plug.add(
        'M05',
        '盖内插头支架',
        'titan',
        mast.cut(next(p.shape for p in lid if p.code == 'S01')).cut(shoulder),
        '盖内粘接支柱，固定插拔方向。',
        'lid',
    )
    plug.add(
        'M06',
        '支柱避让浮材',
        'foam',
        foam.shape.cut(block(37.8, 41, -2.2, 2.2, -3, 33)),
        '留 0.2 mm 安装余量。',
        'lid',
    )
    lines = [
        (
            'M07',
            '风头',
            0.8,
            [
                (57, -14.8, 31),
                (57, -14.8, 29),
                (64.8, -14.8, 29),
                (66, -14.8, 28),
                (66, -14.8, 1),
                (66, 0, 1),
                (58, 0, 1),
                (58, 0, -0.5),
            ],
        ),
        (
            'M08',
            '气室',
            0.65,
            [
                (56, -31.9, 11),
                (56, -31.9, 0.5),
                (61, -29, 0.5),
                (52, -22, 0.5),
                (52, -2, 0.5),
                (52, -2, -0.5),
            ],
        ),
        (
            'M09',
            '泵',
            0.45,
            [
                (58, 32.95, 14),
                (58, 33.65, 14),
                (60, 33.65, 14),
                (60, 33.65, 9),
                (61.5, 23, 1),
                (48, 23, 1),
                (48, 1, 1),
                (48, 1, -0.5),
            ],
        ),
    ]
    for code, name, r, pts in lines:
        plug.add(code, name + '插头引线空间', 'aqua', passage(pts, r), '随背甲整体拔出。', 'lid')
    plug.add(
        'M10',
        '模块身份存储器空间',
        'pcb',
        block(42, 48, -3.5, 0, -0.5, 0.9),
        '含 ROM-ID 的单总线器件及焊盘预留，不等于已定版 PCB。',
        'lid',
    )
    # Rev A explicitly modelled only the screw heads. Add a fixed load path,
    # and use the existing four lid holes rather than pretending the PCB holds the cover.
    shell = next(p.shape for p in base if p.code == 'B01')
    gasket = next(p.shape for p in base if p.code == 'B03')
    roof = next(p.shape for p in lid if p.code == 'S01')
    posts = []
    shanks = []
    channels = []
    for x in (38.75, 65.25):
        for y in (-18.25, 18.25):
            # Flat inner face keeps the post outside the full vertical swept
            # profile of the cell. Narrow it beside the adjacent elastomer band.
            left = x < 52
            support = cyl(2.35, 5, 31, x, y).common(
                block(34 if left else 64.2, 39.8 if left else 70, y - 2.35, y + 2.35, 5, 31)
            )
            if y < 0:
                support = support.cut(block(38.8 if left else 62, 42 if left else 65.2, -17.2, -15.5, 4, 32))
            # Bond the support rib to the cassette end wall below the gasket.
            rib = block(min(x, 34 if x < 52 else 70), max(x, 34 if x < 52 else 70), y - 1.6, y + 1.6, 5, 8)
            support = support.fuse(rib).cut([shell, gasket, roof, cyl(0.80, 26.5, 32, x, y)])
            posts.append(support)
            shanks.append(cyl(0.78, 28, 36, x, y))
            channels.append(cyl(2.65, 4, 32, x, y))
    dock.add(
        'M11',
        '固定侧四点压盖座',
        'titan',
        posts,
        '下舱端壁粘接肋；Ø1.60 攻丝底孔，接合强度待实测。',
        'base',
        4,
    )
    fast = Kit()
    fast.add('M12', 'M2×8 轴部占位', 'steel', shanks, '无螺纹小径；名义啮合 3 mm，拆下再提盖。', 'top', 4)
    from dataclasses import replace

    trimmed = [replace(p, shape=p.shape.cut(channels)) if p.code == 'M06' else p for p in plug]
    blank = [
        replace(p, shape=p.shape.cut(channels)) if p.code == 'B13' else p
        for p in body()
        if p.code in ('B02', 'B05', 'B06', 'B07', 'B13')
    ]
    return [*base, *dock], [*lid, *trimmed], [*screws, *fast], blank


def build():
    OUT.mkdir(parents=True, exist_ok=True)
    base, payload, screws, blank = interface()
    base_shape = Part.makeCompound([p.shape for p in base])
    moving = Part.makeCompound([p.shape for p in payload])
    assembled = [*base, *payload, *screws]
    conflicts = clashes(assembled)
    if conflicts:
        raise ValueError(conflicts)
    reverse = moved(next(p.shape for p in payload if p.code == 'M03'), T(V(), R(Z, 180), V(52, 0, 0)))
    wrong = next(p.shape for p in base if p.code == 'M01').common(reverse).Volume
    assert wrong > 1
    # Translate the whole cassette including harness. Shell/seat contact is intended at lift=0.
    for lift in (0.2, 1, 2, 4, 6, 9, 12, 20, 35, 50):
        interference = base_shape.common(moved(moving, T(V(0, 0, lift), R()))).Volume
        assert interference < 0.0001, (lift, interference)
    assert not clashes(blank, [*base, *screws])
    result = {
        'reversed_key_interference_mm3': round(wrong, 4),
        'lift_samples_mm': [0.2, 1, 2, 4, 6, 9, 12, 20, 35, 50],
        'gas_inlet_mm': json.loads((POD / 'fit.json').read_text())['gas_inlet_mm'],
        'wind_center_mm': json.loads((POD / 'fit.json').read_text())['wind_center_mm'],
        'sites': {},
    }
    for n in (3, 5):
        hinges = [p for p in module(key(n)) if p.code[0] in 'DJ']
        assert not clashes(assembled, hinges)
        gaps = []
        for front in (True, False):
            axis = PATTERN[n - 1 if front else n]
            pivot = 0 if front else PITCH
            limit = YAW_LIMIT if axis == 'Y' else PITCH_LIMIT
            adj = Part.makeCompound(
                [p.shape for p in module(key(n - 1 if front else n + 1)) if p.zone != 'float']
            )
            for angle in range(-limit, limit + 1, 2):
                tr = T(V(pivot, 0, 0), R(Z if axis == 'Y' else Y, angle)) * T(
                    V(-PITCH if front else 0, 0, 0), R()
                )
                bb = moved(adj, tr).optimalBoundingBox(False)
                envelope = moving.optimalBoundingBox(False)
                gap = envelope.XMin - bb.XMax if front else bb.XMin - envelope.XMax
                if gap <= 0:
                    gap = moving.distToShape(moved(adj, tr))[0]
                assert gap > 0
                gaps.append(gap)
        result['sites'][f'B{n:02}'] = {
            'axes': key(n),
            'angle_samples': len(gaps),
            'min_gap_bound_mm': round(min(gaps), 3),
        }
    Gui.showMainWindow()
    doc = App.newDocument('Interchange')
    ctrl = doc.addObject('App::VarSet', 'Swap')
    ctrl.addProperty('App::PropertyEnumeration', 'Installed')
    ctrl.Installed = ['B03 采样 / B05 普通', 'B03 普通 / B05 采样']
    ctrl.addProperty('App::PropertyLength', 'Lift')
    for index, n in enumerate((3, 5)):
        frame = doc.addObject('App::Part', f'B{n:02}')
        frame.Placement = T(V(index * 2 * PITCH, 0, 0), R())
        for group, parts in [
            ('Base', base + [p for p in module(key(n)) if p.code[0] in 'DJ']),
            ('Pod', payload),
            ('Blank', blank),
            ('Fasteners', screws),
        ]:
            node = doc.addObject('App::Part', f'{group}{n}')
            frame.addObject(node)
            if group in ('Pod', 'Blank'):
                op = '==' if group == 'Pod' else '!='
                node.setExpression('Visibility', f'Swap.Installed {op} {index} ? 1 : 0')
            if group == 'Pod':
                node.setExpression('Placement.Base.z', 'min(50 mm; max(0 mm; Swap.Lift))')
            if group == 'Fasteners':
                node.setExpression(
                    'Visibility', f'Swap.Installed != {index} ? 1 : (Swap.Lift == 0 mm ? 1 : 0)'
                )
            for p in parts:
                o = doc.addObject('Part::Feature', f'{group}{n}_{p.code}')
                o.Label = p.code + ' · ' + p.label
                o.Shape = p.shape
                node.addObject(o)
                o.ViewObject.ShapeColor = tuple(c / 255 for c in bytes.fromhex(PALETTE[p.colour][0]))
    doc.recompute()
    Gui.activeDocument().activeView().viewAxonometric()
    Gui.activeDocument().activeView().fitAll()
    native = OUT / 'B03_B05_swap.FCStd'
    doc.saveAs(str(native))
    App.closeDocument(doc.Name)
    read = App.openDocument(str(native))
    for index in (1, 0):
        read.Swap.Installed = index
        read.Swap.Lift = 12
        read.recompute()
        assert read.Pod5.Visibility == bool(index) and read.Pod3.Visibility != bool(index)
        assert read.Blank5.Visibility != bool(index) and read.Pod5.Placement.Base.z == 12
    App.closeDocument(read.Name)
    for code, shape in [('base', base_shape), ('payload', moving)]:
        path = OUT / (code + '.step')
        shape.exportStep(str(path))
        back = Part.read(str(path))
        assert back.isValid() and abs(back.Volume - shape.Volume) < 0.02
    (OUT / 'fit.json').write_text(json.dumps(result, indent=2) + '\n')
    with (OUT / 'slots.csv').open('w', encoding='utf-8-sig', newline='') as f:
        table = csv.writer(f)
        table.writerow(['节位', '节型', '轴距 mm', '底座类别', 'A2 机械互换结论'])
        for n in range(1, 15):
            table.writerow(
                [
                    f'B{n:02}',
                    key(n),
                    PITCH,
                    '主动轮' if n in DRIVES else '被动轮',
                    '数字试配通过'
                    if n in (3, 5)
                    else '需要独立轮驱接口设计'
                    if n in DRIVES
                    else '待验证（不放行）',
                ]
            )
    print(result, flush=True)


if __name__ == '__main__':
    try:
        build()
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    os._exit(0)
