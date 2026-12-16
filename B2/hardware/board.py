# SPDX-License-Identifier: MIT
# Original symbol and footprint geometry: CERN-OHL-P-2.0
"""Regenerate the 4-layer B2 board, refill copper planes and run KiCad checks."""

import json
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from route import GRID, Router
from schematic import DOC, OUT, drawing, export, kicad, uid

from design import BOARD_H, BOARD_W, HOLES, NAME, G, V, pads, parts


def xy(x, y):
    return f'{x + 100:.4f} {y + 65:.4f}'


def silk(x, y, text, size=0.9):
    return f'(gr_text "{text}"(at {xy(x, y)})(layer "F.SilkS")(effects(font(size {size} {size})(thickness .14))))'


def model(pkg):
    # References only: the optional 3D packages are supplied with KiCad.
    models = {
        'LQFP64_10x10_P0.50': 'Package_QFP/LQFP-64_10x10mm_P0.5mm',
        'C0603': 'Capacitor_SMD/C_0603_1608Metric',
        'C0805': 'Capacitor_SMD/C_0805_2012Metric',
        'LED0603': 'LED_SMD/LED_0603_1608Metric',
        'R0603': 'Resistor_SMD/R_0603_1608Metric',
        'SOT23_5': 'Package_TO_SOT_SMD/SOT-23-5',
        'F1206': 'Fuse/Fuse_1206_3216Metric',
    }
    path = (
        f'Connector_PinHeader_2.54mm/PinHeader_1x0{pkg[-1]}_P2.54mm_Vertical'
        if pkg.startswith('HDR')
        else models[pkg]
    )
    filename = path.replace('/', '.3dshapes/') + '.step'
    theta = -90 if pkg.startswith('HDR_H') else 0
    return f'(model "${{KICAD10_3DMODEL_DIR}}/{filename}"(offset(xyz 0 0 0))(scale(xyz 1 1 1))(rotate(xyz 0 0 {theta})))'


def footprint(p, netlist=None):
    mounted = netlist is not None
    ref = p.ref if mounted else 'REF**'
    package = p.package
    name = p.label if mounted else package
    thru = package.startswith('HDR')
    num = len(p.pins)
    if mounted:
        position = f'(uuid "{uid("pcb:" + p.ref)}")(at {xy(p.x, p.y)})(path "/{uid(p.ref)}")'
    else:
        position = ''
    dims = pads(package)
    left = min(a - w / 2 for a, b, w, h, d in dims) - 0.25
    right = max(a + w / 2 for a, b, w, h, d in dims) + 0.25
    top = min(b - h / 2 for a, b, w, h, d in dims) - 0.25
    bottom = max(b + h / 2 for a, b, w, h, d in dims) + 0.25
    ox = (left + right) / 2
    sy = top - (1.1 if thru else 0.65)
    if p.ref == 'U1':
        sy = 0
    if p.ref in ('C6', 'C10'):
        sy = 1.52
    version = '' if mounted else '(version 20240108)(generator "Xunxi")'
    text = f'''(footprint "{name}" {version}(layer "F.Cu"){position}
      (property "Reference" "{ref}"(at {ox} {sy} 0)(layer "F.SilkS")(effects(font(size .8 .8)(thickness .12))))
      (property "Value" "{p.value if mounted else package}"(at {ox} {bottom + 1.2} 0)(layer "F.Fab")(effects(font(size .8 .8)(thickness .12))))
      (attr {'through_hole' if thru else 'smd'})
      (fp_rect(start {left} {top})(end {right} {bottom})(stroke(width .05)(type default))(fill none)(layer "F.CrtYd"))
    '''
    if thru:
        text += f'(fp_rect(start {left - 0.1} {top - 0.1})(end {right + 0.1} {bottom + 0.1})(stroke(width .12)(type default))(fill none)(layer "F.SilkS"))'
    elif num == 64:
        text += '(fp_rect(start -5 -5)(end 5 5)(stroke(width .1)(type default))(fill none)(layer "F.Fab"))'
        text += '(fp_circle(center -5 -4.85)(end -4.76 -4.85)(stroke(width .12)(type default))(fill solid)(layer "F.SilkS"))'
    elif num == 5 or p.ref == 'D1':
        text += f'(fp_line(start {left - 0.1} {top})(end {left - 0.1} {bottom})(stroke(width .14)(type default))(layer "F.SilkS"))'
    for i, (x, y, w, h, d) in enumerate(dims, 1):
        key = ''
        if mounted:
            no, net, typ = netlist[(p.ref, i)]
            key = f'(net {no} "{net}")(pinfunction "{p.signal(i)}")(pintype "{typ}")'
        if thru:
            shape = 'rect' if i == 1 else 'circle'
            desc = f'thru_hole {shape}(at {x} {y})(size {w} {h})(drill {d})(layers "*.Cu" "*.Mask")'
        else:
            desc = f'smd roundrect(at {x} {y})(size {w} {h})(layers "F.Cu" "F.Paste" "F.Mask")(roundrect_rratio .15)'
        text += f'(pad "{i}" {desc}{key})\n'
    return text + model(package) + ')\n'


def make_board():
    root = ET.parse(DOC / 'connections.xml')
    netlist = {}
    nets = {}
    pcb = [
        """(kicad_pcb(version 20240108)(generator "Xunxi")(general(thickness 1.6))(paper "A4")
    (layers(0 "F.Cu" signal)(1 "In1.Cu" power)(2 "In2.Cu" power)(31 "B.Cu" signal)
    (34 "B.Paste" user)(35 "F.Paste" user)(36 "B.SilkS" user)(37 "F.SilkS" user)
    (38 "B.Mask" user)(39 "F.Mask" user)(44 "Edge.Cuts" user)
    (46 "B.CrtYd" user)(47 "F.CrtYd" user)(48 "B.Fab" user)(49 "F.Fab" user))
    (setup(pad_to_mask_clearance 0))(net 0 "")"""
    ]
    for n in root.findall('.//net'):
        name = n.get('name')
        no = n.get('code')
        nets[name.lstrip('/')] = no
        pcb.append(f'(net {no} "{name}")')
        for p in n.findall('node'):
            netlist[(p.get('ref'), int(p.get('pin')))] = (no, name, p.get('pintype', 'passive'))
    for p in parts.values():
        pcb.append(footprint(p, netlist))
    pcb.append(
        f'(gr_rect(start {xy(0, 0)})(end {xy(BOARD_W, BOARD_H)})(stroke(width .1)(type default))(fill none)(layer "Edge.Cuts"))'
    )
    for x, y in HOLES:
        pcb.append(
            f'(gr_circle(center {xy(x, y)})(end {xy(x + 1.6, y)})(stroke(width .1)(type default))(fill none)(layer "Edge.Cuts"))'
        )
    for x, y, text in [
        (9, 7, 'J1 5V'),
        (6, 39.3, 'SENSE'),
        (6, 54.9, 'GAS'),
        (19.8, 59.7, 'WHEEL'),
        (37.8, 59.7, 'REEL'),
        (54.8, 59.7, 'AXIS'),
        (68, 54.2, 'VALVE'),
        (71, 34, 'ENC R'),
        (71, 18.3, 'LINK'),
        (53, 8, 'SWD'),
        (35, 8, 'ENC W'),
        (20, 8, 'I2C'),
    ]:
        pcb.append(silk(x, y, text))
    pcb.append(silk(50, 13, 'XUNXI     S1   /   B2', 1.55))
    pcb.append(silk(50, 16, 'STM32F405    +    3V3 LOGIC', 0.92))
    pcb.append(silk(16, 24, '24V  SENSE  ONLY', 0.8))
    pcb.append(silk(38, 31 + 1.8, 'F405', 0.8))
    router = Router().run()
    for net, a, b in router.segments:
        layer = 'F.Cu' if a[2] == 0 else 'B.Cu'
        width = 0.20 if net in [G, V, '5V_F', '5V_IN'] else 0.18
        pcb.append(
            f'(segment(start {xy(a[0] / GRID, a[1] / GRID)})(end {xy(b[0] / GRID, b[1] / GRID)})(width {width})(layer "{layer}")(net {nets[net]}))'
        )
    for net, x, y in router.vias:
        pcb.append(f'(via(at {xy(x, y)})(size .6)(drill .3)(layers "F.Cu" "B.Cu")(net {nets[net]}))')
    for net, layer in [(G, 'In1.Cu'), (V, 'In2.Cu')]:
        pcb.append(f'''(zone(net {nets[net]})(net_name "/{net}")(layer "{layer}")(hatch edge .5)
            (connect_pads yes(clearance .22))(min_thickness .2)(fill yes(thermal_gap .3)(thermal_bridge_width .35))
            (polygon(pts(xy {xy(0.5, 0.5)})(xy {xy(BOARD_W - 0.5, 0.5)})(xy {xy(BOARD_W - 0.5, BOARD_H - 0.5)})(xy {xy(0.5, BOARD_H - 0.5)}))))''')
    pcb.append(')')
    (OUT / (NAME + '.kicad_pcb')).write_text('\n'.join(pcb) + '\n')
    print(len(router.vias), 'vias,', len(router.segments), 'track segments')


def cam(pcb):
    with tempfile.TemporaryDirectory(dir=OUT.parent) as temp:
        layers = 'F.Cu,In1.Cu,In2.Cu,B.Cu,F.Mask,B.Mask,F.Paste,F.Silkscreen,Edge.Cuts'
        kicad('pcb', 'export', 'gerbers', '--layers', layers, '--check-zones', '-o', temp + '/', pcb)
        kicad(
            'pcb',
            'export',
            'drill',
            '--excellon-units',
            'mm',
            '--excellon-separate-th',
            '-o',
            temp + '/',
            pcb,
        )
        with ZipFile(DOC / 'S1_B2_CAM_review.zip', 'w', ZIP_DEFLATED) as bundle:
            for item in sorted(Path(temp).iterdir()):
                if item.is_file():
                    bundle.write(item, item.name)


def main():
    drawing()
    lib = OUT / 'Xunxi.pretty'
    lib.mkdir(exist_ok=True)
    for p in parts.values():
        (lib / (p.package + '.kicad_mod')).write_text(footprint(p))
    export()
    make_board()
    pcb = NAME + '.kicad_pcb'
    kicad(
        'pcb',
        'drc',
        '--refill-zones',
        '--save-board',
        '--schematic-parity',
        '--format',
        'json',
        '-o',
        '../review/drc.json',
        pcb,
    )
    for name in ('drc', 'erc'):
        checks = json.loads((DOC / (name + '.json')).read_text())
        records = checks['sheets'] if name == 'erc' else [checks]
        for report in records:
            for section in ('violations', 'unconnected_items', 'schematic_parity'):
                for item in report.get(section, []):
                    raise ValueError(f'{name}: {item}')
    kicad(
        'pcb',
        'export',
        'svg',
        '--mode-single',
        '--exclude-drawing-sheet',
        '--fit-page-to-board',
        '--layers',
        'F.Cu,F.Silkscreen,Edge.Cuts',
        '-o',
        '../review/S1_B2_front.svg',
        pcb,
    )
    cam(pcb)
    kicad(
        'pcb',
        'render',
        '--width',
        '1500',
        '--height',
        '1120',
        '--rotate',
        '336,7,348',
        '--perspective',
        '--quality',
        'high',
        '--background',
        'opaque',
        '--zoom',
        '0.87',
        '-o',
        '../review/S1_B2.png',
        pcb,
    )


if __name__ == '__main__':
    main()
