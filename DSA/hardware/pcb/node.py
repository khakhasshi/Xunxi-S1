# SPDX-License-Identifier: MIT
"""Build the populated B11 sensor node; circuit and layout CERN-OHL-P-2.0."""

import json
from copy import deepcopy

from build import AXES, BUS, MATERIALS, Design, generate, prop, pt
from design import pads as b2_pads
from schematic import rectangle, mm
import route

G, V = 'GND', 'LOGIC_3V3'
MCU = (
    'VBAT PC13 PC14 PC15 PF0 PF1 PG10 PC0 PC1 PC2 PC3 PA0 PA1 PA2 VSS VDD PA3 PA4 PA5 PA6 PA7 '
    'PC4 PC5 PB0 PB1 PB2 VSSA VREF+ VDDA PB10 VSS VDD PB11 PB12 PB13 PB14 PB15 PC6 PC7 PC8 PC9 '
    'PA8 PA9 PA10 PA11 PA12 VSS VDD PA13 PA14 PA15 PC10 PC11 PC12 PD2 PB3 PB4 PB5 PB6 PB7 PB8 PB9 VSS VDD'
).split()
MATERIALS.update(
    {
        'MCU': ('STM32G474RET6', 'STM32G474RET6', 'C521608'),
        'CAN': ('TCAN332GDR', 'TCAN332GDR', ''),
        'XO': ('8MHz HCMOS', 'ECS-2520MV-080-CN-TR', ''),
        'PMOS': ('AO3401A', 'AO3401A', 'C15127'),
        'NMOS': ('AO3400A', 'AO3400A', 'C20917'),
        'DIODE': ('SS14', 'SS14', ''),
        '100n': ('100nF', 'GRM188R71C104KA01D', ''),
        '1u': ('1uF', 'GRM188R71C105KA12D', ''),
        '4u7': ('4.7uF', 'GRM188R61A475KE15D', ''),
    }
)


class Node(Design):
    planes = [(G, 'In1.Cu'), (V, 'In2.Cu')]
    radius = 2.2
    via_size = 0.60
    paper = 'A3'
    title = 'B11 / G474   |   A2 dry sensor node   |   externally regulated 3.3 V logic and 3.0 V pump'
    bodies = {
        'LQFP64': (12, 12, 1.60),
        'SOIC8': (6, 5, 1.75),
        'SOT23': (3, 3, 1.45),
        'SMA': (5.5, 2.8, 2.4),
        'XO2520': (2.5, 2, 0.9),
        'RC0603': (1.6, 0.8, 0.95),
        'C0603': (1.6, 0.8, 0.95),
    }
    models = {
        'LQFP64': 'Package_QFP.3dshapes/LQFP-64_10x10mm_P0.5mm',
        'SOIC8': 'Package_SO.3dshapes/SOIC-8_3.9x4.9mm_P1.27mm',
        'SOT23': 'Package_TO_SOT_SMD.3dshapes/SOT-23',
        'SMA': 'Diode_SMD.3dshapes/D_SMA',
        'RC0603': 'Resistor_SMD.3dshapes/R_0603_1608Metric',
        'C0603': 'Capacitor_SMD.3dshapes/C_0603_1608Metric',
    }

    def __init__(self):
        super().__init__('S1_B11_G474_A1', (28, 50), 1.6)
        self.signals, self.nc = {}, {}

    def add(self, ref, pkg, nets, x, y, material='', signals=None):
        self.device(ref, pkg, nets, x, y, material=material)
        self.signals[ref] = signals or [str(i + 1) for i in range(len(nets))]

    @staticmethod
    def pads(pkg):
        if pkg == 'LQFP64':
            return b2_pads('LQFP64')
        if pkg.startswith('WIRE'):
            return [(i * 1.5, 0, 1, 1, 0.50) for i in range(int(pkg[4:]))]
        if pkg == 'SOIC8':
            return [
                (x, y, 1.95, 0.6, 0)
                for x, ys in [(-2.475, range(4)), (2.475, reversed(range(4)))]
                for i in ys
                for y in [(i - 1.5) * 1.27]
            ]
        if pkg == 'SOT23':
            return [(x, y, 1.475, 0.60, 0) for x, y in [(-0.9375, -0.95), (-0.9375, 0.95), (0.9375, 0)]]
        if pkg == 'XO2520':
            return [
                (x, y, 1.05, 0.85, 0) for x, y in [(-0.85, 0.65), (0.85, 0.65), (0.85, -0.65), (-0.85, -0.65)]
            ]
        pitch, w, h = (2.15, 2, 1.8) if pkg == 'SMA' else (0.825, 0.8, 0.95)
        return [(-pitch, 0, w, h, 0), (pitch, 0, w, h, 0)]

    def symbol(self, p):
        names = self.signals[p.ref]
        half = (len(names) + 1) // 2
        top = max(half + 2, 4)
        loc = [
            (-12, half - 1 - 2 * i, 0, 3) if i < half else (12, half - 1 - 2 * (i - half), 180, 3)
            for i in range(len(names))
        ]
        code = p.ref
        pins = ''.join(
            f'(pin passive line(at {pt(x, y)} {a})(length {mm(l)})(name "{name}"(effects(font(size 1 1))))(number "{i}"(effects(font(size 1 1)))))'
            for i, ((x, y, a, l), name) in enumerate(zip(loc, names), 1)
        )
        sym = prop('Reference', p.ref[0], 0, top) + prop('Value', p.value, 0, -top)
        sym += f'(pin_names(offset 1))(in_bom yes)(on_board yes)(symbol "{code}_0_1" {rectangle(-9, half, 9, -half)})(symbol "{code}_1_1" {pins})'
        return code, sym, loc, top

    @staticmethod
    def sheet_xy(p, i):
        if i == 0:
            return 43, 65
        if i <= 6:
            return 108 + 70 * ((i - 1) % 3), 40 + 40 * ((i - 1) // 3)
        return 35 + 62 * ((i - 7) % 5), 109 + 17 * ((i - 7) // 5)


def layout():
    d = Node()
    assign = {
        'VBAT': V,
        'VSS': G,
        'VDD': V,
        'VSSA': G,
        'VDDA': V,
        'VREF+': V,
        'PG10': 'NRST',
        'PF0': 'HSE',
        'PA11': 'CAN_RX',
        'PA12': 'CAN_TX',
        'PA13': 'SWDIO',
        'PA14': 'SWCLK',
        'PB8': 'BOOT0',
        'PA9': 'CO2_RX',
        'PA10': 'CO2_TX',
        'PA2': 'DBG_TX',
        'PA3': 'DBG_RX',
        'PB6': 'ROM_DQ',
        'PB0': 'HEAT_EN',
        'PB1': 'PUMP_EN',
        **dict(zip(('PC0', 'PC1', 'PC2', 'PC3'), AXES)),
    }
    d.add('U1', 'LQFP64', [assign.get(p) for p in MCU], 14, 26, 'MCU', MCU)
    d.add(
        'U2',
        'SOIC8',
        ['CAN_TX', G, V, 'CAN_RX', None, 'CAN_L', 'CAN_H', None],
        18,
        37,
        'CAN',
        'TXD GND VCC RXD NC5 CANL CANH NC8'.split(),
    )
    d.add('Y1', 'XO2520', [V, G, 'HSE', V], 4, 22, 'XO', ['OE', 'GND', 'OUT', 'VDD'])
    d.add('J1', 'WIRE12', BUS, 4, 4, signals=BUS)
    power = [V, G, 'PUMP_IN', 'PUMP_RET', 'CAN_H', 'CAN_L']
    d.add('J2', 'WIRE6', power, 12, 46, signals=power)
    debug = [V, G, 'SWDIO', 'SWCLK', 'NRST', 'DBG_TX', 'DBG_RX']
    d.add('J3', 'WIRE7', debug, 3, 43.5, signals=debug)
    for i, (en, src, output, x, y) in enumerate(
        [('PUMP_EN', 'PUMP_IN', 'PUMP_3V', 5, 10), ('HEAT_EN', V, 'HEAT', 16, 10)]
    ):
        gate = output + '_G'
        d.add('Q' + str(1 + i * 2), 'SOT23', [gate, src, output], x, y, 'PMOS', ['G', 'S', 'D'])
        d.add('Q' + str(2 + i * 2), 'SOT23', [en, G, gate], x + 4, y + 4, 'NMOS', ['G', 'S', 'D'])
        d.add('R' + str(6 + i * 2), 'RC0603', [src, gate], x, y + 4, 'BIAS')
        d.add('R' + str(7 + i * 2), 'RC0603', [en, G], x + 4, y + 7, 'BIAS')
    d.add('D1', 'SMA', ['PUMP_3V', 'PUMP_RET'], 10.5, 7, 'DIODE', ['K', 'A'])
    for i, n in enumerate(AXES):
        d.add('R' + str(i + 1), 'RC0603', [n, V], 24, 9 + 2 * i, 'BIAS')
    d.add('R5', 'RC0603', ['ROM_DQ', V], 24, 18, 'DQ')
    d.add('R10', 'RC0603', ['BOOT0', G], 12, 17, 'BIAS')
    for i, (x, y, rail, value) in enumerate(
        [
            (5, 30, V, '100n'),
            (18, 33.5, V, '100n'),
            (23, 22, V, '100n'),
            (10, 18.5, V, '100n'),
            (12.5, 34, V, '1u'),
            (12.9, 36, V, '100n'),
            (9.5, 36, V, '100n'),
            (10, 38, V, '1u'),
            (5, 25, V, '100n'),
            (23.5, 37, V, '100n'),
            (7, 46, V, '4u7'),
            (5, 27.5, 'NRST', '100n'),
            (5, 19, V, '100n'),
        ],
        1,
    ):
        d.add('C' + str(i), 'C0603', [rail, G], x, y, value)
    d.labels = [
        (12, 2, 'J1  1     A2', 0.85),
        (16, 48, 'J2  1   PWR/CAN', 0.80),
        (7, 41.8, '1   SWD/UART', 0.80),
        (14, 40, 'B11 / G474 A1', 0.80),
        (8, 20, '1', 0.8),
        (15, 32.9, '1', 0.8),
    ]
    route.parts = d.devices
    route.pads = d.pads
    route.G, route.V = G, V
    route.BOARD_W, route.BOARD_H = d.size
    route.HOLES = []
    router = route.Router()
    # Escape the fine-pitch MCU before routing longer nets. Alternate via radii
    # on adjacent leads; inner planes remain dedicated to power and ground.
    for i, net in enumerate(d.devices['U1'].pins):
        if net is None:
            continue
        u, v, *_ = d.pads('LQFP64')[i]
        x, y = route.grid(14 + u), route.grid(26 + v)
        dx, dy = [(-1, 0), (0, 1), (1, 0), (0, -1)][i // 16]
        # Escape toward the package body, keeping the perimeter free for passives.
        path = [(x, y, 0)]
        for step in range(1, 17):
            a, b = x - dx * step, y - dy * step
            if router.block.get((a, b, 0), net) != net:
                break
            path.append((a, b, 0))
            if step >= 5 + (i % 2) * 3 and (a, b) not in router.no_via:
                router.track(net, path)
                router.via(net, a, b)
                pins = router.pins[net]
                pins[pins.index((x, y, False))] = (a, b, True)
                break
    for net, pins in router.pins.items():
        if net in (G, V):
            continue
        for j, pin in enumerate(pins):
            if pin[2]:
                continue
            path = router.search(net, pin, None)
            router.track(net, path)
            a, b = path[-1][:2]
            router.via(net, a, b)
            pins[j] = (a, b, True)
    initial = router
    priority = []
    for attempt in range(30):
        router = deepcopy(initial)
        try:
            router.run(priority=priority)
            break
        except ValueError as error:
            net = error.args[0][0]
            if net in priority:
                raise
            priority.append(net)
    else:
        raise RuntimeError('Could not route node')
    for net, a, b in router.segments:
        width = 0.25 if net in ('PUMP_IN', 'PUMP_RET', 'PUMP_3V') else 0.18
        d.trace(
            net,
            'F' if a[2] == 0 else 'B',
            width,
            (a[0] / route.GRID, a[1] / route.GRID),
            (b[0] / route.GRID, b[1] / route.GRID),
        )

    # Remove escape vias where the completed connection stayed on top copper.
    def touches(segment, x, y):
        a, b = segment[3:]
        return (
            min(a[0], b[0]) <= x <= max(a[0], b[0])
            and min(a[1], b[1]) <= y <= max(a[1], b[1])
            and (x - a[0]) * (b[1] - a[1]) == (y - a[1]) * (b[0] - a[0])
        )

    d.vias = [
        (n, x, y)
        for n, x, y in router.vias
        if n in (G, V) or {'F', 'B'} == {s[1] for s in d.tracks if s[0] == n and touches(s, x, y)}
    ]
    return d


if __name__ == '__main__':
    d = layout()
    generate(d)
    # PCB x maps to shell x, PCB y (from upper edge) to shell +y; populated side faces down.
    # Allow 0.20 mm on the blank face for dielectric mounting film under B12/M01.
    envelopes = [{'ref': 'PCB', 'x': 38, 'y': -25, 'z': -12.2, 'size': [28, 50, 1.6]}]
    for p in d.devices.values():
        if p.package in d.bodies:
            w, h, t = d.bodies[p.package]
        else:
            w = (len(p.pins) - 1) * 1.5 + 1
            h = 1
            t = 1.5
        x = p.x - (w / 2 if p.material else 0.5)
        envelopes.append(
            {'ref': p.ref, 'x': 38 + x, 'y': -25 + p.y - h / 2, 'z': -12.2 - t, 'size': [w, h, t]}
        )
        if not p.material:
            envelopes.append(
                {'ref': p.ref + '_tails', 'x': 38 + x, 'y': -25 + p.y - h / 2, 'z': -10.6, 'size': [w, h, 1]}
            )
    # For face-down mount, viewed from underside: PCB x -> +shell x, PCB y -> +shell y.
    (d.folder / 'envelopes.json').write_text(json.dumps(envelopes, indent=2) + '\n')
    # Explicit assembly orientation, independent of optional KiCad 3-D libraries.
    drawing = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="420" height="750" viewBox="0 0 28 50">',
        '<rect width="28" height="50" rx="2.2" fill="#183c39"/>',
    ]
    for p in d.devices.values():
        if p.material:
            w, h, _ = d.bodies[p.package]
            drawing.append(
                f'<rect x="{p.x - w / 2}" y="{p.y - h / 2}" width="{w}" height="{h}" fill="#344e57" stroke="white" stroke-width=".065"/>'
            )
        for i, (x, y, w, h, _) in enumerate(d.pads(p.package)):
            color = '#ff9960' if i == 0 else '#b7c4c1'
            drawing.append(
                f'<rect x="{p.x + x - w / 2}" y="{p.y + y - h / 2}" width="{w}" height="{h}" fill="{color}"/>'
            )
        drawing.append(
            f'<text x="{p.x}" y="{p.y + 0.22 if p.material else p.y + 1.3}" font-family="sans-serif" font-size=".72" font-weight="bold" text-anchor="middle" fill="white">{p.ref}</text>'
        )
    (d.folder / 'fab/assembly.svg').write_text('\n'.join([*drawing, '</svg>']))
