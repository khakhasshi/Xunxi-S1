# SPDX-License-Identifier: MIT
# Original electrical and PCB design: CERN-OHL-P-2.0
"""Generate and check the A2 wind head and its passive, externally powered bench adapter."""

import csv
import json
import math
import subprocess
import sys
import tempfile
import uuid
import xml.etree.ElementTree as ET
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parents[2] / 'B2/hardware'))
from design import Part
from schematic import prop, pt, symbol
from tools import tool

AXES = ('XP', 'XM', 'YP', 'YM')
BUS = ('GND', 'PUMP_3V', 'PUMP_RET', 'LOGIC_3V3', 'CO2_TX', 'CO2_RX', 'ROM_DQ', 'HEAT', *AXES)
MATERIALS = {
    'NTC0402': ('10k NTC B3380', 'NCP15XH103F03RC', 'C77131'),
    'HEATER': ('150R 1%', '0603WAF1500T5E', 'C22808'),
    'BIAS': ('10k 1%', '0603WAF1002T5E', 'C25804'),
    'DQ': ('4k7 1%', '0603WAF4701T5E', 'C23162'),
}


@dataclass
class Device(Part):
    angle: int = 0
    material: str = ''


def dims(pkg):
    # (centre x/y, land width/height, plated finished hole); local footprint axes.
    if pkg in ('R0402', 'R0603'):
        pitch, w, h = (0.50, 0.55, 0.62) if pkg == 'R0402' else (0.825, 0.8, 0.95)
        return [(-pitch, 0, w, h, 0), (pitch, 0, w, h, 0)]
    if pkg == 'LEADS6':
        return [(x, y, 0.65, 0.65, 0.30) for x in (-0.43, 0.43) for y in (-0.86, 0, 0.86)]
    pitch = 1.5 if pkg == 'A2ROW12' else 2.54
    count = int(pkg.split('ROW')[-1])
    d, hole = (1.05, 0.55) if pitch == 1.5 else (1.70, 1.0)
    return [(i * pitch, 0, d, d, hole) for i in range(count)]


class Design:
    def __init__(self, name, size, thickness):
        self.name = name
        self.size = size
        self.thickness = thickness
        self.folder = ROOT / name
        self.devices = {}
        self.tracks = []
        self.vias = []
        self.labels = []
        self.holes = []
        self.id = uuid.uuid5(uuid.NAMESPACE_URL, 'https://github.com/khakhasshi/Xunxi-S1/' + name)

    def uid(self, key):
        return str(uuid.uuid5(self.id, key))

    def device(self, ref, pkg, pins, x, y, angle=0, material='', note=''):
        value = MATERIALS[material][0] if material else pkg
        self.devices[ref] = Device(ref, value, pkg, list(pins), x, y, note, angle, material)

    def trace(self, net, layer, width, *pts):
        self.tracks.extend((net, layer, width, a, b) for a, b in zip(pts, pts[1:]))

    def pin(self, ref, n):
        p = self.devices[ref]
        x, y, *_ = dims(p.package)[n - 1]
        rad = math.radians(p.angle)
        return round(p.x + x * math.cos(rad) + y * math.sin(rad), 5), round(
            p.y - x * math.sin(rad) + y * math.cos(rad), 5
        )


def head():
    d = Design('S1_WIND_A1', (11, 11), 0.8)
    for i, (net, x, y, a) in enumerate(
        zip(AXES, [2.5, -2.5, 0, 0], [0, 0, -2.5, 2.5], [-90, -90, 0, 0], strict=True), 1
    ):
        d.device(f'RT{i}', 'R0402', (net, 'GND'), 5.5 + x, 5.5 + y, a, 'NTC0402')
    d.device('R1', 'R0603', ('HEAT', 'GND'), 5.5, 5.5, material='HEATER')
    # Six enamel-wire feedthroughs centred at CAD (+4,0), inside the 2.7 mm opening.
    d.device('J1', 'LEADS6', ('XP', 'XM', 'GND', 'YP', 'HEAT', 'YM'), 9.47, 5.5)

    def route(net, layer, *pts):
        d.trace(net, layer, 0.20, *[(5.5 + x, 5.5 + y) for x, y in pts])

    route('XP', 'F', (2.5, -0.5), (2.86, -0.86), (3.54, -0.86))
    route('YP', 'F', (-0.5, -2.5), (0.2, -3.2), (2.4, -3.2), (4.4, -1.2), (4.4, -0.86))
    route('YM', 'F', (-0.5, 2.5), (0.2, 3.2), (2.25, 3.2), (4.4, 1.05), (4.4, 0.86))
    route('XM', 'F', (-2.5, -0.5), (-2.95, -0.95), (-3.5, -0.95))
    route('XM', 'B', (-3.5, -0.95), (1.70, -0.95), (2.65, 0), (3.54, 0))
    route('HEAT', 'F', (-0.825, 0), (-1.6, 0))
    route('HEAT', 'B', (-1.6, 0), (0.1, 1.7), (5.04, 1.7), (5.04, 0.25), (4.79, 0), (4.4, 0))
    d.vias = [('XM', 2, 4.55), ('HEAT', 3.9, 5.5)]
    route('GND', 'F', (0.825, 0), (1.325, 0.5), (2.5, 0.5), (2.86, 0.86), (3.54, 0.86))
    route('GND', 'F', (0.5, -2.5), (1.3, -1.7), (1.3, -0.475), (0.825, 0))
    route('GND', 'F', (0.5, 2.5), (1.3, 1.7), (1.3, 0.525), (1.325, 0.5))
    route('GND', 'F', (-2.5, 0.5), (-1.7, 1.3), (0.2, 1.3), (0.825, 0.675), (0.825, 0))
    d.labels = [(5.5, 1.05, '+Y', 0.8), (5.5, 9.9, 'S1 W1', 0.85), (9.04, 3.6, '1', 0.8)]
    return d


def bench():
    d = Design('S1_A2_BENCH_A1', (50, 35), 1.6)
    d.device('J1', 'A2ROW12', BUS, 10, 6)
    d.device('J2', 'HDRROW12', BUS, 6, 16)
    d.device('J3', 'HDRROW2', ('VREF', 'GND'), 40.5, 29)
    d.device('J4', 'HDRROW6', ('GND', 'HEAT', *AXES), 21.24, 29)
    for i, net in enumerate(BUS, 1):
        x, y = d.pin('J1', i)
        u, v = d.pin('J2', i)
        d.trace(net, 'F', 0.65 if i in (1, 2, 3) else 0.35, (x, y), (u, v))
    for i, net in enumerate(AXES, 1):
        x, y = d.pin('J2', 8 + i)
        ref = f'R{i}'
        d.device(ref, 'R0603', (net, 'VREF'), x, 21, -90, 'BIAS')
        d.trace(net, 'B', 0.3, (x, y), d.pin('J4', 2 + i))
        d.trace(net, 'F', 0.25, (x, y), d.pin(ref, 1))
        d.trace('VREF', 'F', 0.25, d.pin(ref, 2), (x, 24))
        if i > 1:
            d.trace('VREF', 'F', 0.3, (d.pin('J2', 7 + i)[0], 24), (x, 24))
    d.trace('VREF', 'F', 0.3, (d.pin('J2', 12)[0], 24), (39, 24), (40.5, 25.5), d.pin('J3', 1))
    d.trace('HEAT', 'B', 0.35, d.pin('J2', 8), d.pin('J4', 2))
    d.trace('GND', 'F', 0.4, d.pin('J2', 1), (6, 26), (8, 28), (20.24, 28), d.pin('J4', 1))
    d.trace('GND', 'B', 0.4, d.pin('J4', 1), (23.74, 31.5), (40.54, 31.5), d.pin('J3', 2))
    d.device('R5', 'R0603', ('LOGIC_3V3', 'ROM_DQ'), 17.4, 20, material='DQ')
    d.trace('LOGIC_3V3', 'F', 0.25, d.pin('J2', 4), (13.62, 18), (15.62, 20), d.pin('R5', 1))
    d.trace('ROM_DQ', 'F', 0.25, d.pin('R5', 2), (20, 20), (21.24, 18.76), d.pin('J2', 7))
    d.holes = [(3, 3), (47, 3), (3, 32), (47, 32)]
    d.labels = [
        (19, 2.5, 'J1  A2  /  1.50', 1.1),
        (8, 6, '1', 0.8),
        (6, 13.4, '1', 0.8),
        (20, 12.5, 'J2  IO  /  2.54', 0.95),
        (35, 3.6, 'S1 / A2', 1.25),
        (42, 7, 'BENCH A1', 1),
        (27, 26.1, 'G H XP XM YP YM', 0.83),
        (41, 26.1, 'REF G', 0.85),
        (14, 32.5, 'EXT SUPPLY ONLY', 0.9),
    ]
    return d


def schematic(d):
    lib = {}
    body = []
    for i, p in enumerate(d.devices.values()):
        code, definition, locations, top = getattr(d, 'symbol', symbol)(p)
        lib[code] = definition
        x, y = (36 + 62 * (i % 3), 38 + 40 * (i // 3))
        if hasattr(d, 'sheet_xy'):
            x, y = d.sheet_xy(p, i)
        props = (
            prop('Reference', p.ref, x, y - top)
            + prop('Value', p.value, x, y + top)
            + prop('Footprint', p.label, x, y, True)
        )
        ids = []
        for i, ((u, v, angle, _), net) in enumerate(zip(locations, p.pins, strict=True), 1):
            key = f'{p.ref}:{i}'
            start = pt(x + u, y - v)
            if net is None:
                body.append(f'(no_connect(at {start})(uuid "{d.uid("nc" + key)}"))')
                ids.append(f'(pin "{i}"(uuid "{d.uid("p" + key)}"))')
                continue
            end = pt(x + u + (-5 if angle == 0 else 5), y - v)
            body.append(
                f'(wire(pts(xy {start})(xy {end}))(stroke(width 0)(type default))(uuid "{d.uid("w" + key)}"))'
            )
            body.append(
                f'(label "{net}"(at {end} {180 if angle == 0 else 0})(effects(font(size 1.05 1.05))(justify {"right" if angle == 0 else "left"} bottom))(uuid "{d.uid("l" + key)}"))'
            )
            ids.append(f'(pin "{i}"(uuid "{d.uid("p" + key)}"))')
        body.append(
            f'(symbol(lib_id "Xunxi:{code}")(at {pt(x, y)} 0)(unit 1)(in_bom yes)(on_board yes)(dnp no)(uuid "{d.uid(p.ref)}"){props}{"".join(ids)}(instances(project "{d.name}"(path "/{d.id}"(reference "{p.ref}")(unit 1)))))'
        )
    local = '\n'.join(f'(symbol "Xunxi:{c}" {v})' for c, v in lib.items())
    ext = local.replace('"Xunxi:', '"')
    (d.folder / 'Xunxi.kicad_sym').write_text(f'(kicad_symbol_lib(version 20241209)(generator "Xunxi"){ext})')
    for k, ext in [('sym', '.kicad_sym'), ('fp', '.pretty')]:
        (d.folder / (k + '-lib-table')).write_text(
            f'({k}_lib_table (version 7) (lib (name "Xunxi")(type "KiCad")(uri "${{KIPRJMOD}}/Xunxi{ext}")(options "")(descr "A2 prototype library")))\n'
        )
    paper = f'(title_block(title "{d.name}")(rev "A1")(company "Xunxi S1 / CERN-OHL-P-2.0"))'
    note = (
        'Four matched NTC arms / 150 ohm central heater'
        if not d.holes
        else '12-pin passive dock fixture / external regulated supplies and DAQ'
    )
    body.append(
        f'(text "{getattr(d, "title", note)}"(exclude_from_sim no)(at 16 15 0)(effects(font(size 2 2))(justify left bottom))(uuid "{d.uid("title")}"))'
    )
    (d.folder / (d.name + '.kicad_sch')).write_text(
        f'(kicad_sch(version 20250114)(generator "Xunxi")(uuid "{d.id}")(paper "{getattr(d, "paper", "A4")}"){paper}(lib_symbols {local})\n'
        + '\n'.join(body)
        + '\n(sheet_instances(path "/"(page "1"))))\n'
    )


def footprint(d, p, nets=None):
    mounted = nets is not None
    name = p.label if mounted else p.package
    s = (
        f'(footprint "{name}" '
        + ('' if mounted else '(version 20240108)(generator "Xunxi")')
        + '(layer "F.Cu")'
    )
    if mounted:
        s += f'(uuid "{d.uid("pcb" + p.ref)}")(at {p.x} {p.y} {p.angle})(path "/{d.uid(p.ref)}")'
    shape = getattr(d, 'pads', dims)(p.package)
    tht = shape[0][-1] > 0
    left = min(x - w / 2 for x, y, w, h, dr in shape) - 0.20
    right = max(x + w / 2 for x, y, w, h, dr in shape) + 0.20
    top = min(y - h / 2 for x, y, w, h, dr in shape) - 0.20
    bottom = max(y + h / 2 for x, y, w, h, dr in shape) + 0.20
    for key, value, dy in [
        ('Reference', p.ref if mounted else 'REF**', top - 0.65),
        ('Value', p.value if mounted else p.package, bottom + 0.65),
    ]:
        s += f'(property "{key}" "{value}"(at 0 {dy} {p.angle if mounted else 0})(layer "F.Fab")(effects(font(size .8 .8)(thickness .12))))'
    s += f'(attr {"through_hole" if tht else "smd"})(fp_rect(start {left} {top})(end {right} {bottom})(stroke(width .05)(type default))(fill none)(layer "F.CrtYd"))'
    if not tht and hasattr(d, 'bodies'):
        w, h, _ = d.bodies[p.package]
        s += f'(fp_rect(start {-w / 2} {-h / 2})(end {w / 2} {h / 2})(stroke(width .05)(type default))(fill none)(layer "F.Fab"))'
        model = d.models.get(p.package)
        if model:
            s += f'(model "${{KICAD10_3DMODEL_DIR}}/{model}.step"(offset(xyz 0 0 0))(scale(xyz 1 1 1))(rotate(xyz 0 0 0)))'
    elif not tht:
        w, h = (1.0, 0.50) if p.package == 'R0402' else (1.60, 0.80)
        s += f'(fp_rect(start {-w / 2} {-h / 2})(end {w / 2} {h / 2})(stroke(width .05)(type default))(fill none)(layer "F.Fab"))'
        size = '0402_1005Metric' if p.package == 'R0402' else '0603_1608Metric'
        s += f'(model "${{KICAD10_3DMODEL_DIR}}/Resistor_SMD.3dshapes/R_{size}.step"(offset(xyz 0 0 0))(scale(xyz 1 1 1))(rotate(xyz 0 0 0)))'
    for i, (x, y, w, h, dr) in enumerate(shape, 1):
        kind = f'thru_hole {"rect" if i == 1 else "circle"}' if tht else 'smd roundrect'
        layers = (
            f'(drill {dr})(layers "*.Cu" "*.Mask")'
            if tht
            else '(layers "F.Cu" "F.Mask" "F.Paste")(roundrect_rratio .15)'
        )
        s += f'(pad "{i}" {kind}(at {x} {y} {p.angle if mounted else 0})(size {w} {h}){layers}'
        if mounted:
            net = p.pins[i - 1]
            name = ('/' + net) if net else d.nc[(p.ref, i)]
            signal = d.signals[p.ref][i - 1] if hasattr(d, 'signals') else '~'
            s += f'(net {nets[name.lstrip("/")]} "{name}")(pinfunction "{signal}")(pintype "passive")'
        s += ')'
    return s + ')\n'


def board(d, nets):
    layers = '(0 "F.Cu" signal)(31 "B.Cu" signal)(34 "B.Paste" user)(35 "F.Paste" user)(36 "B.SilkS" user)(37 "F.SilkS" user)(38 "B.Mask" user)(39 "F.Mask" user)(44 "Edge.Cuts" user)(46 "B.CrtYd" user)(47 "F.CrtYd" user)(48 "B.Fab" user)(49 "F.Fab" user)'
    w, h = d.size
    if hasattr(d, 'planes'):
        layers = layers.replace('(31 ', '(1 "In1.Cu" power)(2 "In2.Cu" power)(31 ')
    text = [
        f'(kicad_pcb(version 20240108)(generator "Xunxi")(general(thickness {d.thickness}))(paper "A4")(layers {layers})(setup(pad_to_mask_clearance 0)(aux_axis_origin 0 {h}))(net 0 "")'
    ]
    text.extend(
        f'(net {num} "{"" if name.startswith("unconnected-") else "/"}{name}")' for name, num in nets.items()
    )
    library = d.folder / 'Xunxi.pretty'
    library.mkdir(exist_ok=True)
    for p in d.devices.values():
        (library / (p.package + '.kicad_mod')).write_text(footprint(d, p))
        text.append(footprint(d, p, nets))
    edge = '(stroke(width .05)(type default))(layer "Edge.Cuts")'
    # Same 0.7 mm XY corner radius as S17; adapter uses 1 mm corners.
    r = getattr(d, 'radius', 1 if d.holes else 0.7)
    for x0, y0, x1, y1 in [(r, 0, w - r, 0), (w, r, w, h - r), (w - r, h, r, h), (0, h - r, 0, r)]:
        text.append(f'(gr_line(start {x0} {y0})(end {x1} {y1}){edge})')
    for cx, cy, start in [(w - r, r, -90), (w - r, h - r, 0), (r, h - r, 90), (r, r, 180)]:
        pts = [
            (cx + r * math.cos(math.radians(start + a)), cy + r * math.sin(math.radians(start + a)))
            for a in (0, 45, 90)
        ]
        text.append(
            '(gr_arc'
            + ''.join(
                f'({k} {a:.6f} {b:.6f})' for k, (a, b) in zip(('start', 'mid', 'end'), pts, strict=True)
            )
            + edge
            + ')'
        )
    for x, y in d.holes:
        text.append(f'(gr_circle(center {x} {y})(end {x + 1.6} {y}){edge})')
    for x, y, label, s in d.labels:
        text.append(
            f'(gr_text "{label}"(at {x} {y})(layer "F.SilkS")(effects(font(size {s} {s})(thickness .13))))'
        )
    for net, layer, width, (x, y), (u, v) in d.tracks:
        text.append(
            f'(segment(start {x} {y})(end {u} {v})(width {width})(layer "{layer}.Cu")(net {nets[net]}))'
        )
    for net, x, y in d.vias:
        text.append(
            f'(via(at {x} {y})(size {getattr(d, "via_size", 0.65)})(drill .3)(layers "F.Cu" "B.Cu")(net {nets[net]}))'
        )
    for net, layer in getattr(d, 'planes', ()):
        text.append(
            f'(zone(net {nets[net]})(net_name "/{net}")(layer "{layer}")(hatch edge .5)(connect_pads yes(clearance .22))(min_thickness .2)(fill yes(thermal_gap .3)(thermal_bridge_width .35))(polygon(pts(xy .5 .5)(xy {w - 0.5} .5)(xy {w - 0.5} {h - 0.5})(xy .5 {h - 0.5}))))'
        )
    (d.folder / (d.name + '.kicad_pcb')).write_text('\n'.join(text) + '\n)\n')


def generate(d):
    d.folder.mkdir(parents=True, exist_ok=True)
    out = d.folder / 'fab'
    out.mkdir(exist_ok=True)

    def cli(*args):
        subprocess.run([tool('kicad-cli'), *map(str, args)], cwd=d.folder, check=True, capture_output=True)

    sch = d.name + '.kicad_sch'
    pcb = d.name + '.kicad_pcb'
    project = {
        'meta': {'filename': d.name + '.kicad_pro', 'version': 1},
        'sheets': [[str(d.id), 'Root']],
        'board': {
            'design_settings': {
                'meta': {'version': 2},
                'rules': {
                    'min_clearance': 0.15,
                    'min_track_width': 0.18,
                    'min_copper_edge_clearance': 0.35,
                    'min_through_hole_diameter': 0.30,
                    'min_hole_to_hole': 0.25,
                },
            }
        },
    }
    if hasattr(d, 'planes'):
        project['net_settings'] = {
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
        }
    (d.folder / (d.name + '.kicad_pro')).write_text(json.dumps(project, indent=2) + '\n')
    schematic(d)
    with tempfile.TemporaryDirectory() as tmp:
        xml = Path(tmp) / 'net.xml'
        cli('sch', 'export', 'netlist', '--format', 'kicadxml', '-o', xml, sch)
        expected = defaultdict(set)
        for p in d.devices.values():
            for i, n in enumerate(p.pins, 1):
                if n is not None:
                    expected[n].add((p.ref, str(i)))
        nets = {}
        for n in ET.parse(xml).findall('.//net'):
            name = n.get('name').removeprefix('/')
            if name.startswith('unconnected-'):
                node = n.find('node')
                ref, i = node.get('ref'), int(node.get('pin'))
                assert d.devices[ref].pins[i - 1] is None
                d.nc[ref, i] = name
                nets[name] = n.get('code')
                continue
            assert expected[name] == {(node.get('ref'), node.get('pin')) for node in n.findall('node')}, name
            nets[name] = n.get('code')
        assert {n for n in nets if not n.startswith('unconnected-')} == set(expected)
        board(d, nets)
    for typ, file in [('sch', sch), ('pcb', pcb)]:
        cmd = 'erc' if typ == 'sch' else 'drc'
        args = [] if typ == 'sch' else ['--schematic-parity']
        if typ == 'pcb' and hasattr(d, 'planes'):
            args += ['--refill-zones', '--save-board']
        cli(typ, cmd, *args, '--format', 'json', '-o', out / (cmd + '.json'), file)
        checks = json.loads((out / (cmd + '.json')).read_text())
        issues = [
            v
            for report in checks.get('sheets', [checks])
            for k in ('violations', 'unconnected_items', 'schematic_parity')
            for v in report.get(k, [])
        ]
        if issues:
            raise ValueError((d.name, cmd, issues))
    cli('sch', 'export', 'pdf', '-o', out / 'schematic.pdf', sch)
    cli(
        'pcb',
        'export',
        'svg',
        '--mode-single',
        '--exclude-drawing-sheet',
        '--fit-page-to-board',
        '--layers',
        'F.Cu,F.Silkscreen,Edge.Cuts',
        '-o',
        out / 'front.svg',
        pcb,
    )
    cli(
        'pcb',
        'render',
        '--width',
        '1200',
        '--height',
        '840',
        '--quality',
        'high',
        '--background',
        'opaque',
        '--zoom',
        '.90',
        '-o',
        out / 'front.png',
        pcb,
    )
    with tempfile.TemporaryDirectory() as tmp:
        cli(
            'pcb',
            'export',
            'gerbers',
            '--use-drill-file-origin',
            '--layers',
            'F.Cu,'
            + ('In1.Cu,In2.Cu,' if hasattr(d, 'planes') else '')
            + 'B.Cu,F.Mask,B.Mask,F.Paste,F.Silkscreen,B.Silkscreen,Edge.Cuts',
            '-o',
            tmp + '/',
            pcb,
        )
        cli(
            'pcb',
            'export',
            'drill',
            '--drill-origin',
            'plot',
            '--excellon-units',
            'mm',
            '--excellon-separate-th',
            '-o',
            tmp + '/',
            pcb,
        )
        with ZipFile(out / (d.name + '_Gerber.zip'), 'w', ZIP_DEFLATED) as z:
            for path in sorted(Path(tmp).iterdir()):
                z.write(path, path.name)
    with (out / 'BOM.csv').open('w', newline='', encoding='utf-8-sig') as f:
        writer = csv.writer(f)
        writer.writerow(['Comment', 'Designator', 'Footprint', 'LCSC Part #', 'MPN'])
        for key, (value, mpn, lcsc) in MATERIALS.items():
            matched = [p for p in d.devices.values() if p.material == key]
            if matched:
                writer.writerow([value, ','.join(p.ref for p in matched), matched[0].package, lcsc, mpn])
    with tempfile.TemporaryDirectory() as tmp:
        pos = Path(tmp) / 'pos.csv'
        cli(
            'pcb',
            'export',
            'pos',
            '--format',
            'csv',
            '--units',
            'mm',
            '--side',
            'front',
            '--smd-only',
            '--use-drill-file-origin',
            '-o',
            pos,
            pcb,
        )
        with pos.open() as stream:
            placed = list(csv.DictReader(stream))
        assert {r['Ref'] for r in placed} == {p.ref for p in d.devices.values() if p.material}
        with (out / 'CPL.csv').open('w', newline='', encoding='utf-8-sig') as f:
            writer = csv.writer(f)
            writer.writerow(['Designator', 'Mid X', 'Mid Y', 'Layer', 'Rotation'])
            for r in placed:
                p = d.devices[r['Ref']]
                x, y, angle = map(float, (r['PosX'], r['PosY'], r['Rot']))
                assert (
                    math.isclose(x, p.x) and math.isclose(y, d.size[1] - p.y) and angle % 360 == p.angle % 360
                )
                writer.writerow([p.ref, f'{x:.3f}mm', f'{y:.3f}mm', 'Top', angle % 360])
    print(d.name, 'ERC/DRC/parity OK:', len(nets), 'nets', len(d.tracks), 'segments', len(d.vias), 'vias')


if __name__ == '__main__':
    for design in (head(), bench()):
        generate(design)
    dist = ROOT.parents[2] / 'dist'
    dist.mkdir(exist_ok=True)
    with ZipFile(dist / 'S1_A2_PCB_A1.zip', 'w', ZIP_DEFLATED) as bundle:
        bundle.write(ROOT / 'README.md', 'README.md')
        for design in (head(), bench()):
            for path in sorted(design.folder.rglob('*')):
                if path.is_file() and (
                    path.parent.name in ('fab', 'Xunxi.pretty')
                    or path.suffix in ('.kicad_pro', '.kicad_pcb', '.kicad_sch', '.kicad_sym')
                    or path.name.endswith('-lib-table')
                ):
                    bundle.write(path, path.relative_to(ROOT))
        for p in ('LICENSE', 'LICENSES/CERN-OHL-P-2.0.txt', 'LICENSES/CC-BY-4.0.txt', 'NOTICE.md'):
            bundle.write(ROOT.parents[2] / p, p)
