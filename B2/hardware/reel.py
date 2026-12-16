# SPDX-License-Identifier: MIT
# Original mechanical concept: CERN-OHL-P-2.0
"""B2 reel station: dimensional interface study, built with FreeCAD Python."""

import csv
import json
import math
import os
import sys
import traceback
from pathlib import Path

import FreeCAD as App
import Part

ROOT = Path(__file__).resolve().parent
SPEC = json.loads((ROOT / 'power.json').read_text())
OUT = ROOT / 'reel'
V = App.Vector
Y = V(0, 1, 0)
INK = '253745'
GOLD = 'FFA922'
STEEL = 'A2BBC7'
CYAN = '10A7A5'
LIGHT = 'CBD9DD'
DARK = '101D27'
records = []


def cyl(x, z, r, start, end):
    return Part.makeCylinder(r, end - start, V(x, start, z), Y)


def ring(x, z, r, inside, start, end):
    return cyl(x, z, r, start, end).cut(cyl(x, z, inside, start - 1, end + 1))


def box(x1, x2, y1, y2, z1, z2):
    return Part.makeBox(x2 - x1, y2 - y1, z2 - z1, V(x1, y1, z1))


def part(code, title, colour, shape, notes):
    if not shape.Solids or not shape.isValid():
        raise ValueError(code)
    records.append((code, title, colour, shape, notes))


def layout():
    core = SPEC['reel_core_mm'] / 2
    span = SPEC['reel_width_mm']
    od = SPEC['cable_od_mm']
    half = span / 2
    plate = box(-100, 433, -150, 132, 0, 8)
    for x in (-88, 421):
        for y in (-139, 121):
            plate = plate.cut(Part.makeCylinder(4.5, 10, V(x, y, -1)))
    part('R01', '岸端底板', INK, plate, 'M8 工装孔，台架坐标，非机内件')
    part('R02', '空心鼓芯', STEEL, ring(0, 107, core, core - 4, -half, half), '绕线工作面 Ø110 × 110')
    for i, k in enumerate([-1, 1]):
        a, b = sorted((k * half, k * (half + 5)))
        flange = ring(0, 107, 80, 6.12, a, b)
        for j in range(6):
            angle = j * math.pi / 3
            flange = flange.cut(cyl(30 * math.cos(angle), 107 + 30 * math.sin(angle), 13, a - 1, b + 1))
        part(f'R0{3 + i}', '开孔挡盘', GOLD, flange, '左右挡盘，实际锁固待设计')
        a, b = sorted((k * 67, k * 75))
        part(
            f'R0{5 + i}',
            '轴承支架',
            INK,
            box(-29, 29, a, b, 8, 136).cut(cyl(0, 107, 14.1, a - 1, b + 1)),
            '装配间隙尚未定公差',
        )
        part(f'R0{7 + i}', '轴承包络', CYAN, ring(0, 107, 14, 6.05, a, b), '轴承占位 12 × 28 × 8')
    part('R09', '卷筒轴', STEEL, cyl(0, 107, 6, -89, 88), '键、离合及止退待细化')
    part('R10', '减速与手动释放占位', DARK, cyl(0, 107, 28, -144, -89), '待测启动力矩、制动及断电释放')
    part('R11', '电气旋转接口占位', CYAN, cyl(0, 107, 21, 88, 125), '需验证电源接触电阻与差分数据完整性')
    # Discrete rings show occupied space, never a bend-qualified cable solid.
    turns = int(span / od)
    remaining = 1000 * SPEC['fixed_length_m']
    layers = []
    idx = 0
    while remaining > 1e-5:
        radius = core + (0.5 + idx) * od
        if radius + od / 2 > 80:
            raise ValueError('Exceeds drum envelope')
        n = min(turns, remaining / (2 * math.pi * radius))
        stack = []
        for k in range(math.ceil(n)):
            y = (k - (turns - 1) * 0.5) * od * (-1 if idx % 2 else 1)
            stack.append(
                Part.makeTorus(radius, od * 0.5 - 0.06, V(0, y, 107), Y, 0, 360, 360 * min(1, n - k))
            )
        part(
            f'L{idx + 1:02d}',
            '绕线层占位',
            INK if idx else DARK,
            Part.makeCompound(stack),
            '分圈表达；未建连续导线路径',
        )
        layers.append(
            {'radius_mm': radius, 'turns': round(n, 4), 'length_m': round(2 * math.pi * radius * n / 1000, 5)}
        )
        remaining -= 2 * math.pi * radius * n
        idx += 1
    for i, (x, z, r) in enumerate([(126, 84, 32), (210, 133, 32), (294, 84, 32), (383, 96, 20)], 1):
        code = 'G' + str(i)
        part(
            code + '0',
            ['入线导轮', '测力轮', '出线导轮', '切向计长轮'][i - 1],
            GOLD if i == 2 else STEEL,
            ring(x, z, r, 4.1, -27, 27),
            '导轮芯半径 32 mm；小计长轮为切向测量，不作弯折导轮',
        )
        part(code + '1', '滚轮轴', INK, cyl(x, z, 4, -39, 39), '轴端传感器位置待核')
        for j, k in enumerate((-1, 1)):
            a, b = sorted((k * 29, k * 36))
            base = 24 if i == 2 else 8
            part(
                code + str(2 + j),
                '滚轮支座',
                INK,
                box(x - 17, x + 17, a, b, base, z + 14).cut(cyl(x, z, 4.1, a - 1, b + 1)),
                '传感器和安装孔待实配',
            )
        if i == 2:
            part(
                'F01',
                '测力平台占位',
                CYAN,
                box(x - 22, x + 22, -40, 40, 8, 24),
                '经导轮角度和砝码标定后使用，接口为调理后张力',
            )
        if i == 4:
            part('E01', '计长编码器占位', CYAN, cyl(x, z, 14, 39, 55), '1024 counts/rev，输出接 J8')
    for i, one in enumerate(records):
        for two in records[:i]:
            a, b = one[3], two[3]
            if a.BoundBox.intersect(b.BoundBox) and a.common(b).Volume > 0.001:
                raise ValueError((one[0], two[0]))
    return {
        'cable_layers': layers,
        'full_radius_mm': layers[-1]['radius_mm'],
        'capstan_mm_per_count': math.pi * SPEC['meter_diameter_mm'] / SPEC['counts_per_turn'],
        'ideal_nm_at_6N': 6 * layers[-1]['radius_mm'] / 1000,
        'no_load_rpm_at_0_3m_s': round(300 * 30 / (math.pi * layers[0]['radius_mm']), 3),
        'static_pairs_checked': len(records) * (len(records) - 1) // 2,
        'model': 'Envelope only. No live cable routing.',
    }


def build():
    import FreeCADGui as Gui

    Gui.showMainWindow()
    import ImportGui
    import PartGui  # noqa: F401 - register view providers
    from pivy import coin  # noqa: F401 - register camera types

    OUT.mkdir(exist_ok=True)
    summary = layout()
    doc = App.newDocument('S1_reel')
    doc.License = 'CERN-OHL-P-2.0'
    doc.CreatedBy = 'khakhasshi and Xunxi S1 contributors'
    doc.Comment = 'S1 B2 / 岸端卷盘与计长测力台架 · 尺寸占位 / github.com/khakhasshi/Xunxi-S1'
    with (OUT / 'reel_bom.csv').open('w', encoding='utf-8-sig', newline='') as f:
        out = csv.writer(f, lineterminator='\n')
        out.writerow(['件号', '名称', '说明'])
        for code, title, colour, shape, note in records:
            item = doc.addObject('Part::Feature', code)
            item.Shape = shape
            item.Label = f'{code}   {title}'
            item.ViewObject.ShapeColor = tuple(c / 255 for c in bytes.fromhex(colour))
            item.ViewObject.DisplayMode = 'Shaded'
            item.addProperty('App::PropertyString', 'DesignNote')
            item.DesignNote = note
            out.writerow([code, title, note])
    doc.recompute()
    view = Gui.activeDocument().activeView()
    view.viewAxonometric()
    view.fitAll()
    name = OUT / 'S1_B2_reel.FCStd'
    step = OUT / 'S1_B2_reel.step'
    tmp = ROOT.parent / 'build'
    tmp.mkdir(exist_ok=True)
    scratch = tmp / name.name
    if scratch.exists():
        scratch.unlink()
    doc.saveAs(str(scratch))
    scratch.replace(name)
    ImportGui.export(doc.Objects, str(step))
    raw = step.read_bytes()
    step.write_bytes(
        raw.replace(
            b'HEADER;',
            b'HEADER;\n/* Xunxi S1 contributors - CERN-OHL-P-2.0, github.com/khakhasshi/Xunxi-S1 */',
            1,
        )
    )
    App.closeDocument(doc.Name)
    doc = App.openDocument(str(name))
    doc.recompute()
    assert len(doc.Objects) == len(records) and all(o.Shape.isValid() for o in doc.Objects)
    shape = Part.read(str(step))
    assert shape.isValid() and len(shape.Solids) == sum(len(r[3].Solids) for r in records)
    summary.update(features=len(records), step_solids=len(shape.Solids))
    (OUT / 'reel.json').write_text(json.dumps(summary, indent=2) + '\n')
    print('REEL', summary)


if __name__ == '__main__':
    code = 0
    try:
        build()
    except Exception:  # noqa: BLE001 - report all OCCT errors before exiting the embedded Qt process
        traceback.print_exc()
        code = 1
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)
