# SPDX-License-Identifier: MIT
"""Generate self-contained KiCad symbols and an editable, connected A3 schematic."""

import json
import subprocess
import sys
import uuid
import xml.etree.ElementTree as ET
from collections import defaultdict

from design import NAME, ROOT, parts, tables

sys.path.insert(0, str(ROOT.parent))
from tools import tool

ID = uuid.uuid5(uuid.NAMESPACE_URL, 'https://github.com/khakhasshi/Xunxi-S1/B2/IO')
OUT = ROOT / 'kicad'
DOC = ROOT / 'review'


def uid(key):
    return str(uuid.uuid5(ID, key))


def mm(v):
    return f'{v * 1.27:.4f}'


def pt(x, y):
    return f'{mm(x)} {mm(y)}'


def line(x, y, x1, y1):
    return f'(polyline (pts (xy {pt(x, y)})(xy {pt(x1, y1)}))(stroke(width 0.254)(type default))(fill(type none)))'


def rectangle(x, y, dx, dy):
    return f'(rectangle(start {pt(x, y)})(end {pt(dx, dy)})(stroke(width 0.254)(type default))(fill(type background)))'


def prop(label, value, x, y, hidden=False):
    return f'(property "{label}" "{value}" (at {pt(x, y)} 0)(effects(font(size 1.1 1.1)){"(hide yes)" if hidden else ""}))'


def symbol(p):
    kind = p.ref[0]
    if p.ref == 'U1':
        geometry = rectangle(-13, 33, 13, -33)
        loc = [(-16, 31 - 2 * i, 0, 3) for i in range(32)] + [(16, -31 + 2 * i, 180, 3) for i in range(32)]
        top = 35
    elif p.ref == 'U2':
        geometry = rectangle(-7, 5, 7, -5)
        loc = [(-10, 3, 0, 3), (-10, 0, 0, 3), (-10, -3, 0, 3), (10, -3, 180, 3), (10, 3, 180, 3)]
        top = 7
    elif kind == 'J':
        num = len(p.pins)
        geometry = rectangle(-2, num, 2, -num)
        loc = [(-5, num - 1 - 2 * i, 0, 3) for i in range(num)]
        for _, y, _, _ in loc:
            geometry += line(-2, y, 1, y)
        top = num + 1.7
    else:
        top = 2.6
        loc = [(-4, 0, 0, 2), (4, 0, 180, 2)]
        geometry = rectangle(-2, 0.8, 2, -0.8)
        if kind == 'C':
            geometry = (
                line(-0.4, 1.2, -0.4, -1.2)
                + line(0.4, 1.2, 0.4, -1.2)
                + line(-2, 0, -0.4, 0)
                + line(0.4, 0, 2, 0)
            )
        if kind == 'F':
            geometry += line(-2, 0, 2, 0)
        if kind == 'D':
            geometry = (
                line(-2, 0, 2, 0)
                + line(-1, -1.2, -1, 1.2)
                + line(-1, 0, 1, 1.2)
                + line(-1, 0, 1, -1.2)
                + line(1, -1.2, 1, 1.2)
            )
    code = {'R': 'R', 'C': 'C', 'F': 'Fuse', 'D': 'LED'}.get(kind, p.ref + '_' + p.value.replace(' ', '_'))
    pins = ''
    for i, (x, y, angle, length) in enumerate(loc, 1):
        pins += f'''(pin {p.electrical(i)} line (at {pt(x, y)} {angle})(length {mm(length)})
        (name "{p.signal(i)}"(effects(font(size 1 1))))(number "{i}"(effects(font(size 1 1)))))'''
    show = '(pin_names (offset 1.016))' if kind == 'U' else '(pin_names (offset 0)(hide yes))'
    if kind not in 'UJ':
        show += '(pin_numbers (hide yes))'
    general = (
        prop('Reference', kind, 0, top)
        + prop('Value', code, 0, -top)
        + prop('Footprint', '', 0, 0, True)
        + prop('Datasheet', '~', 0, 0, True)
    )
    expr = f'''{show}(exclude_from_sim no)(in_bom yes)(on_board yes){general}
        (symbol "{code}_0_1" {geometry})(symbol "{code}_1_1" {pins})'''
    return code, expr, loc, top


def drawing():
    OUT.mkdir(exist_ok=True)
    DOC.mkdir(exist_ok=True)
    syms = {}
    body = []
    coords = {'U1': (51, 68), 'U2': (136, 36)}
    for i in range(12):
        coords[f'J{i + 1}'] = (238 + 54 * (i // 6), 35 + 18 * (i % 6))
    power = [
        'F1',
        'C2',
        'C3',
        'D1',
        'R19',
        'R1',
        'R2',
        'C1',
        'C4',
        'C5',
        'C6',
        'C7',
        'C8',
        'C9',
        'C10',
        'C11',
    ]
    for i, ref in enumerate(power):
        coords[ref] = (120 + 55 * (i % 2), 55 + 10 * (i // 2))
    for i, ref in enumerate(
        [
            'C12',
            'R4',
            'R3',
            'R5',
            'R6',
            'R17',
            'C13',
            'R18',
            'C14',
            'R7',
            'R8',
            'R9',
            'R10',
            'R11',
            'R12',
            'R13',
            'R14',
            'R15',
            'R16',
        ]
    ):
        coords[ref] = (32 + 65 * (i % 5), 151 + 12 * (i // 5))

    def note(x, y, words, size=1.6):
        body.append(
            f'(text "{words}"(exclude_from_sim no)(at {pt(x, y)} 0)(effects(font(size {size} {size}))(justify left bottom))(uuid "{uid(words)}"))'
        )

    note(14, 16, 'XUNXI  /  S1     +     B2     |     CONTROLLER   &   SENSOR   INTERFACE', 3.2)
    note(14, 23, '01    Cortex-M4F   /   HSI 16 MHz', 2.1)
    note(102, 23, '02    Logic supply   /   24 V sense only', 2.1)
    note(216, 23, '03    Bench harness   /   GPIO 3.3 V', 2.1)
    note(14, 115, 'UART1   115200 8N1  >  full-duplex RS-422 adapter')
    note(14, 120, 'UART2   38400 8N1    >  SprintIR-R')
    note(14, 125, 'UART3   115200 8N1  >  external joint gateway')
    note(14, 130, 'TIM3   20 kHz PWM   |   TIM4 / TIM8   quadrature')
    note(14, 141, '04    Reset, bias, ADC filters and safe default levels', 2.1)
    note(
        14,
        201,
        'WH = traction     RL = reel     •     All high-current switches, sensor conditioning and differential transceivers are external.',
        1.5,
    )
    note(
        14,
        206,
        'J1: isolated 5 V input / GND / 24 V monitor. Never connect a motor or solenoid directly to a signal header.',
        1.5,
    )
    for ref, p in parts.items():
        x, y = coords[ref]
        code, definition, loc, top = symbol(p)
        syms[code] = definition
        attrs = (
            prop('Reference', ref, x, y - top)
            + prop('Value', p.value, x, y + top)
            + prop('Footprint', p.label, x, y, True)
            + prop('Datasheet', '~', x, y, True)
        )
        pin_ids = ''
        for i, ((u, v, angle, _), net) in enumerate(zip(loc, p.pins, strict=True), 1):
            pos = pt(x + u, y - v)
            key = ref + ':' + str(i)
            pin_ids += f'(pin "{i}"(uuid "{uid(key)}"))'
            if not net:
                body.append(f'(no_connect(at {pos})(uuid "{uid("nc" + key)}"))')
                continue
            left = angle == 0
            end = pt(x + u + (-3 if left else 3), y - v)
            body.append(
                f'(wire(pts(xy {pos})(xy {end}))(stroke(width 0)(type default))(uuid "{uid("wire" + key)}"))'
            )
            body.append(
                f'(label "{net}"(at {end} {180 if left else 0})(effects(font(size 1.05 1.05))(justify {"right" if left else "left"} bottom))(uuid "{uid("name" + key)}"))'
            )
        body.append(f'''(symbol(lib_id "Xunxi:{code}")(at {pt(x, y)} 0)(unit 1)
          (exclude_from_sim no)(in_bom yes)(on_board yes)(dnp no)(uuid "{uid(ref)}")
          {attrs}{pin_ids}(instances(project "{NAME}"(path "/{ID}"(reference "{ref}")(unit 1)))))''')
    local = '\n'.join(f'(symbol "Xunxi:{k}" {v})' for k, v in syms.items())
    external = local.replace('"Xunxi:', '"')
    (OUT / 'Xunxi.kicad_sym').write_text(
        f'(kicad_symbol_lib (version 20241209)(generator "Xunxi")\n{external}\n)\n'
    )
    for kind, ext in [('sym', '.kicad_sym'), ('fp', '.pretty')]:
        (OUT / (kind + '-lib-table')).write_text(
            f'({kind}_lib_table (version 7) (lib (name "Xunxi")(type "KiCad")(uri "${{KIPRJMOD}}/Xunxi{ext}")(options "")(descr "B2 original library")))\n'
        )
    sheet = (
        f'''(kicad_sch(version 20250114)(generator "Xunxi")(uuid "{ID}")(paper "A3")
        (title_block(title "S1 B2   •   Bench controller")(rev "B2.0")(company "Xunxi S1 / CERN-OHL-P-2.0"))
        (lib_symbols {local})\n'''
        + '\n'.join(body)
        + '\n(sheet_instances(path "/"(page "1"))))\n'
    )
    (OUT / (NAME + '.kicad_sch')).write_text(sheet)
    rules = {
        'min_clearance': 0.15,
        'min_track_width': 0.15,
        'min_via_diameter': 0.55,
        'min_through_hole_diameter': 0.28,
        'min_copper_edge_clearance': 0.35,
        'min_hole_clearance': 0.20,
        'min_hole_to_hole': 0.25,
        'min_silk_clearance': 0.1,
        'min_text_height': 0.75,
        'min_text_thickness': 0.1,
    }
    project = {
        'meta': {'filename': NAME + '.kicad_pro', 'version': 1},
        'board': {'design_settings': {'rules': rules, 'meta': {'version': 2}}},
        'net_settings': {
            'classes': [
                {
                    'name': 'Default',
                    'clearance': 0.15,
                    'track_width': 0.18,
                    'via_diameter': 0.6,
                    'via_drill': 0.3,
                }
            ],
            'meta': {'version': 3},
        },
        'sheets': [[str(ID), 'Root']],
    }
    (OUT / (NAME + '.kicad_pro')).write_text(json.dumps(project, indent=2) + '\n')
    tables()


def kicad(*args):
    result = subprocess.run([tool('kicad-cli'), *args], cwd=OUT, capture_output=True, text=True, check=False)
    print(
        '\n'.join(
            s for s in result.stdout.splitlines() if not s.startswith(('Build Tech layer ', 'Rendering: '))
        )
    )
    if result.returncode:
        print(result.stderr[-700:], file=sys.stderr)
        result.check_returncode()


def export():
    sch = NAME + '.kicad_sch'
    for args in [
        ('erc', '--format', 'json', '-o', '../review/erc.json'),
        ('export', 'pdf', '-o', '../review/S1_B2_schematic.pdf'),
        ('export', 'netlist', '--format', 'kicadxml', '-o', '../review/connections.xml'),
    ]:
        kicad('sch', *args, sch)
    xml = DOC / 'connections.xml'
    xml.write_text(xml.read_text().replace(OUT.as_posix() + '/', ''))
    root = ET.parse(xml)
    nets = defaultdict(set)
    for n in root.findall('.//net'):
        key = n.get('name').lstrip('/')
        for p in n.findall('node'):
            nets[key].add((p.get('ref'), int(p.get('pin'))))
    wanted = defaultdict(set)
    for ref, p in parts.items():
        for i, key in enumerate(p.pins, 1):
            if key:
                wanted[key].add((ref, i))
    for key, contacts in wanted.items():
        if nets[key] != contacts:
            raise ValueError((key, contacts.symmetric_difference(nets[key])))
    print(len(parts), 'components,', len(wanted), 'connected nets verified by KiCad')


if __name__ == '__main__':
    drawing()
    export()
