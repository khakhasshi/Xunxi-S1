# SPDX-License-Identifier: MIT
# Board geometry and circuit: CERN-OHL-P-2.0. Distances in mm.
"""One connectivity source for B2's electrical drawing, PCB, BOM and wire list."""

import csv
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NAME = 'S1_B2'
BOARD_W, BOARD_H = 76, 62
HOLES = [(4, 4), (72, 4), (72, 58), (4, 58)]
V, G = '3V3', 'GND'
PINOUT = [
    'VBAT',
    'PC13',
    'PC14',
    'PC15',
    'PH0',
    'PH1',
    'NRST',
    'PC0',
    'PC1',
    'PC2',
    'PC3',
    'VSSA',
    'VDDA',
    'PA0',
    'PA1',
    'PA2',
    'PA3',
    'VSS',
    'VDD',
    'PA4',
    'PA5',
    'PA6',
    'PA7',
    'PC4',
    'PC5',
    'PB0',
    'PB1',
    'PB2',
    'PB10',
    'PB11',
    'VCAP1',
    'VDD',
    'PB12',
    'PB13',
    'PB14',
    'PB15',
    'PC6',
    'PC7',
    'PC8',
    'PC9',
    'PA8',
    'PA9',
    'PA10',
    'PA11',
    'PA12',
    'PA13',
    'VCAP2',
    'VDD',
    'PA14',
    'PA15',
    'PC10',
    'PC11',
    'PC12',
    'PD2',
    'PB3',
    'PB4',
    'PB5',
    'PB6',
    'PB7',
    'BOOT0',
    'PB8',
    'PB9',
    'VSS',
    'VDD',
]
LINES = {
    'VDD': V,
    'VBAT': V,
    'VDDA': V,
    'VSS': G,
    'VSSA': G,
    'VCAP1': 'VCAP1',
    'VCAP2': 'VCAP2',
    'NRST': 'NRST',
    'BOOT0': 'BOOT0',
    'PA13': 'SWDIO',
    'PA14': 'SWCLK',
    'PA0': 'BUS_ADC',
    'PA1': 'PULL_ADC',
    'PA4': 'CURRENT_ADC',
    'PA2': 'GAS_TX',
    'PA3': 'GAS_RX',
    'PA9': 'LINK_TX',
    'PA10': 'LINK_RX',
    'PB10': 'JOINT_TX',
    'PB11': 'JOINT_RX',
    'PB8': 'SCL',
    'PB9': 'SDA',
    'PA6': 'WH_PWM',
    'PB0': 'WH_DIR',
    'PB1': 'WH_SLEEP_N',
    'PA7': 'RL_PWM',
    'PC4': 'RL_DIR',
    'PC5': 'RL_SLEEP_N',
    'PB6': 'WH_A',
    'PB7': 'WH_B',
    'PC6': 'RL_A',
    'PC7': 'RL_B',
    'PB12': 'WET',
    'PB13': 'AX_TRIP',
    'PB14': 'STOP',
    'PB15': 'WH_FAULT_N',
    'PC8': 'VALVES',
    'PC9': 'PUMP',
}


@dataclass
class Part:
    ref: str
    value: str
    package: str
    pins: list
    x: float
    y: float
    note: str

    @property
    def label(self):
        return 'Xunxi:' + self.package

    def signal(self, i):
        if self.ref == 'U1':
            return PINOUT[i - 1]
        if self.ref == 'U2':
            return ['IN', 'GND', 'EN', 'NC', 'OUT'][i - 1]
        if self.ref == 'D1':
            return 'K' if i == 1 else 'A'
        return '~'

    def electrical(self, i):
        if self.ref == 'U1':
            if self.pins[i - 1] in (V, G):
                return 'power_in'
            if self.pins[i - 1] in ('VCAP1', 'VCAP2'):
                return 'power_out'
            if self.pins[i - 1] in (
                'NRST',
                'BOOT0',
                'BUS_ADC',
                'CURRENT_ADC',
                'PULL_ADC',
                'WET',
                'STOP',
                'WH_FAULT_N',
                'AX_TRIP',
                'WH_A',
                'WH_B',
                'RL_A',
                'RL_B',
                'GAS_RX',
                'LINK_RX',
                'JOINT_RX',
                'SWCLK',
            ):
                return 'input'
            if self.pins[i - 1] in (
                'WH_PWM',
                'WH_DIR',
                'WH_SLEEP_N',
                'RL_PWM',
                'RL_DIR',
                'RL_SLEEP_N',
                'LINK_TX',
                'GAS_TX',
                'JOINT_TX',
                'PUMP',
                'VALVES',
            ):
                return 'output'
            return 'bidirectional'
        if self.ref == 'U2':
            return ['power_in', 'power_in', 'input', 'no_connect', 'power_out'][i - 1]
        if self.ref == 'J1' and i in (1, 2):
            return 'power_out'
        if self.ref == 'F1' and i == 2:
            return 'power_out'  # The fused 5 V source for U2.
        if self.ref.startswith('J') and self.pins[i - 1] in (
            'WH_A',
            'WH_B',
            'RL_A',
            'RL_B',
            'GAS_RX',
            'LINK_RX',
            'JOINT_RX',
            'STOP',
            'AX_TRIP',
            'WET',
            'WH_FAULT_N',
            'SWCLK',
        ):
            return 'output'
        return 'passive'


parts = {}


def add(ref, value, pkg, pins, x, y, note):
    parts[ref] = Part(ref, value, pkg, pins, x, y, note)


add(
    'U1',
    'STM32F405RGT6',
    'LQFP64_10x10_P0.50',
    [LINES.get(n) for n in PINOUT],
    38,
    31,
    'ST · internal HSI 16 MHz',
)
add('U2', 'AP2112K-3.3', 'SOT23_5', ['5V_F', G, '5V_F', None, V], 15, 12, 'Diodes Inc. / 5 V logic rail only')
add('F1', 'PTC 0.5A', 'F1206', ['5V_IN', '5V_F'], 9.75, 10, '5 V input only · 6 V min rating')
add('D1', 'PWR green', 'LED0603', [G, 'PWR_LED'], 10, 20, 'K = pad 1')

# Contact numbers are the harness order, not the numbering on remote modules.
ports = [
    ('POWER', 5, 11, 'V', ['5V_IN', G, 'VBUS_SENSE'], '逻辑 5 V / 共地 / 24 V 仅测量'),
    ('ANALOG', 5, 29, 'V', [G, 'PULL_IN', 'CURRENT_IN', G], '张力调理器 0.2–2.7 V；电流 1 V/A'),
    ('SPRINT', 5, 45, 'V', [V, 'GAS_TX', 'GAS_RX', G], 'P20 · 38400 8N1；TX 接模块 RX'),
    (
        'WHEEL',
        16,
        56.5,
        'H',
        [G, 'WH_PWM', 'WH_DIR', 'WH_SLEEP_N', 'WH_FAULT_N'],
        'P06 · PH/EN 模式；电机另供 12 V',
    ),
    ('REEL', 34, 56.5, 'H', [G, 'RL_PWM', 'RL_DIR', 'RL_SLEEP_N'], '外置卷盘桥 · PWM + DIR；驱动另供电'),
    (
        'AXIS',
        51,
        56.5,
        'H',
        [G, 'JOINT_TX', 'JOINT_RX', 'AX_TRIP'],
        '外置执行器网关 · 115200 8N1；正常时 AX_TRIP 拉低',
    ),
    (
        'AUX',
        71,
        39,
        'V',
        [G, 'WET', 'STOP', 'VALVES', 'PUMP', G],
        '干燥和急停正常均接地；阀泵信号至外部开关板',
    ),
    ('RL ENC', 71, 24, 'V', [V, 'RL_A', 'RL_B', G], '计长轮编码器 A/B · 1024 计数/转'),
    ('LINK', 71, 11, 'V', [G, 'LINK_TX', 'LINK_RX'], '短线 TTL 3.3 V 接外置全双工 RS-422 / USB 适配器'),
    ('SWD', 48, 5, 'H', [V, 'SWCLK', G, 'SWDIO', 'NRST'], 'SWD · 3V3 仅作电平参考'),
    ('WH ENC', 31, 5, 'H', [G, 'WH_A', 'WH_B', V], '新增轮轴 A/B 编码器 · 输出轴 1024 计数/转'),
    ('I2C', 16, 5, 'H', [V, 'SCL', 'SDA', G], 'LSM6DSOX 0x6A + P28 SHT45 0x44，短总线'),
]
for index, (name, x, y, direction, nets, note) in enumerate(ports, 1):
    add('J' + str(index), name, 'HDR_' + direction + str(len(nets)), nets, x, y, note)


def passive(ref, value, a, b, x, y, role, size='0603'):
    add(ref, value, ref[0] + size, [a, b], x, y, role)


passive('R1', '100k', 'VBUS_SENSE', 'BUS_ADC', 15, 29, '0.1% 50 V sense only')
passive('R2', '10k', 'BUS_ADC', G, 20, 29, '0.1% ADC divider')
passive('C1', '100n', 'BUS_ADC', G, 20, 32, 'X7R ADC low-pass')
passive('C2', '4u7', '5V_F', G, 10, 14, 'X7R 10 V regulator input', '0805')
passive('C3', '10u', V, G, 20, 11, 'X7R 10 V regulator output', '0805')
passive('C4', '1u', V, G, 28.75, 34, 'VDDA bulk')
passive('C5', '10n', V, G, 28.75, 31, 'VDDA bypass')
for i, (x, y) in enumerate([(34, 39), (45.75, 39), (46.75, 25.5), (33, 22)], 6):
    passive('C' + str(i), '100n', V, G, x, y, 'VDD bypass')
passive('C10', '2u2', 'VCAP1', G, 42, 39, 'X7R low ESR · VCAP1')
passive('C11', '2u2', 'VCAP2', G, 46.75, 28.5, 'X7R low ESR · VCAP2')
passive('C12', '100n', 'NRST', G, 28.75, 28, 'reset filtering')
passive('R3', '10k', 'BOOT0', G, 38, 22, 'boot from flash')
passive('R4', '10k', 'NRST', V, 28.75, 25, 'reset bias')
passive('R5', '4k7', 'SCL', V, 25, 14, 'I2C clock pull-up')
passive('R6', '4k7', 'SDA', V, 25, 17, 'I2C data pull-up')
for i, (net, x, y) in enumerate(
    [
        ('WH_PWM', 23, 45),
        ('WH_SLEEP_N', 23, 48),
        ('RL_PWM', 33, 45),
        ('RL_SLEEP_N', 33, 48),
        ('PUMP', 62, 45),
        ('VALVES', 62, 48),
    ],
    7,
):
    passive('R' + str(i), '10k', net, G, x, y, 'reset pulldown')
for i, (net, x, y) in enumerate(
    [('WET', 58, 35), ('STOP', 58, 38), ('AX_TRIP', 51, 45), ('WH_FAULT_N', 46, 45)], 13
):
    passive('R' + str(i), '10k', net, V, x, y, 'status pull-up')
passive('R17', '1k', 'CURRENT_IN', 'CURRENT_ADC', 15, 35, 'series filter')
passive('C13', '100n', 'CURRENT_ADC', G, 20, 35, 'ADC filter')
passive('R18', '1k', 'PULL_IN', 'PULL_ADC', 15, 38, 'series filter')
passive('C14', '100n', 'PULL_ADC', G, 20, 38, 'ADC filter')
passive('R19', '1k', V, 'PWR_LED', 15, 20, 'power indicator')


def pads(pkg):
    if pkg.startswith('LQFP'):
        offsets = [i * 0.5 - 3.75 for i in range(16)]
        return (
            [(-5.675, d, 1.55, 0.30, 0) for d in offsets]
            + [(d, 5.675, 0.30, 1.55, 0) for d in offsets]
            + [(5.675, -d, 1.55, 0.30, 0) for d in offsets]
            + [(-d, -5.675, 0.30, 1.55, 0) for d in offsets]
        )
    if pkg == 'SOT23_5':
        return [
            (x, y, 1.325, 0.60, 0)
            for x, y in [(-1.1375, -0.95), (-1.1375, 0), (-1.1375, 0.95), (1.1375, 0.95), (1.1375, -0.95)]
        ]
    if pkg.startswith('HDR'):
        return [
            ((i * 2.54 if pkg[4] == 'H' else 0), (0 if pkg[4] == 'H' else i * 2.54), 1.7, 1.7, 1.0)
            for i in range(int(pkg[5:]))
        ]
    half, w, h = {
        'R0603': (0.825, 0.8, 0.95),
        'C0603': (0.775, 0.9, 0.95),
        'C0805': (0.95, 1.0, 1.45),
        'F1206': (1.40, 1.25, 1.75),
        'LED0603': (0.8, 0.88, 0.95),
    }[pkg]
    return [(-half, 0, w, h, 0), (half, 0, w, h, 0)]


def tables():
    with (ROOT / 'bom.csv').open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.writer(f, lineterminator='\n')
        writer.writerow(['Ref', 'Value', 'Package', 'Count', 'Notes'])
        for p in parts.values():
            writer.writerow([p.ref, p.value, p.package, 1, p.note])
    with (ROOT / 'harness.csv').open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.writer(f, lineterminator='\n')
        writer.writerow(['Connector', 'Port', 'Pin', 'Net', 'STM32 pin', 'Interface'])
        for p in parts.values():
            if not p.ref.startswith('J'):
                continue
            for i, net in enumerate(p.pins, 1):
                net_adc = {'VBUS_SENSE': 'BUS_ADC', 'CURRENT_IN': 'CURRENT_ADC', 'PULL_IN': 'PULL_ADC'}.get(
                    net, net
                )
                signal = next((n for n, s in LINES.items() if n.startswith('P') and s == net_adc), '—')
                writer.writerow([p.ref, p.value, i, net, signal, p.note])
