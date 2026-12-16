# SPDX-License-Identifier: MIT
"""End-to-end experiments. Tests exercise the ARM ELF, never a Python controller replica."""

import csv
import hashlib
import json
import math
import subprocess

from plant import PERIOD, Snake
from power import OUT, transients
from sensors import fit, inspect_log, localize, reference_image, thermal
from tools import HERE, IMAGES, tool
from wire import COMMAND, FIELDS, Controller, Mode, pack, sample


def require(condition, reason):
    if not condition:
        raise AssertionError(reason)


def stopped(t, mask):
    require(
        t['mode'] == Mode.TRIP
        and t['faults'] & mask == mask
        and not any((t['flags'], t['pwm'], t['winch'], *t['joints'])),
        f'Unhandled fault: {t}',
    )


def uart_test():
    faults = {}
    with Controller() as c:

        def issue(mode=Mode.OFF, velocity=0, **inputs):
            return c.request(mode, velocity, raw=sample(**inputs))

        r = issue()
        require(
            23975 <= r['bus_mv'] <= 24025 and r['ppm'] == 455 and abs(r['temp_centi'] - 2400) <= 1,
            'ADC/SHT conversion',
        )
        require(issue(Mode.DRIVE, 160)['mode'] == Mode.OFF, 'Command armed a stopped robot')
        require(issue(bad_crc=True)['temp_centi'] is None, 'Accepted corrupt SHT45 word')
        require(issue(gas=b' Z 00125\r\n', scale=10)['ppm'] == 1250, 'GSS scale')
        require(issue(gas=b' Z 99X00\r\n')['ppm'] is None, 'Accepted corrupt SprintIR')
        # 16-bit sequence wrap, duplicate/reordered bytes and a damaged command.
        c.seq = 65533
        issue()
        issue(Mode.ARM)
        t = issue(Mode.DRIVE, 160)
        require(c.seq == 0 and t['pwm'] > 0, 'Sequence rollover')
        frame = pack(0x10, c.seq, COMMAND.pack(Mode.DRIVE, 0, -100, 0) + sample())
        c.tx.write(frame)
        c.tx.write(frame[:-1] + bytes([frame[-1] ^ 2]))
        c.tx.write(pack(0x11, 42, COMMAND.pack(Mode.DRIVE, 0, -100, 0)))
        t = issue(Mode.DRIVE, 160)
        require(t['dropped'] >= 3 and t['pwm'] > 0, 'Replay / CRC / wrong target accepted')
        # The controller itself must signal loss without another host packet.
        kind, _, value = c.receive(1.0)
        timeout = int.from_bytes(value, 'little')
        require(kind == 0xE0 and 250 <= timeout <= 255, 'Missing independent SysTick timeout')
        stopped(issue(Mode.DRIVE, 120), 1)
        require(issue(Mode.CLEAR)['mode'] == Mode.OFF, 'Clear must leave output off')
        tests = [
            ('emergency', Mode.ESTOP, 0, {}, 2),
            ('voltage', Mode.DRIVE, 110, {'bus': 18.0}, 4),
            ('current', Mode.DRIVE, 110, {'current': 2.8}, 8),
            ('leak', Mode.SAMPLE, 0, {'digital': 1}, 16),
            ('tension', Mode.DRIVE, 145, {'pull': 7.1}, 32),
            ('bridge', Mode.DRIVE, 100, {'digital': 2}, 64),
            ('gyro', Mode.DRIVE, 90, {'valid': 29}, 128),
            ('command', Mode.DRIVE, 310, {}, 256),
            ('gas', Mode.SAMPLE, 0, {'gas': b'bad'}, 128),
            ('pull_open', Mode.RECOVER, 0, {'pull': -2}, 128),
            ('local_stop', Mode.SAMPLE, 0, {'digital': 4}, 2),
            ('axis', Mode.DRIVE, 120, {'digital': 8}, 64),
        ]
        for name, mode, v, inputs, mask in tests:
            issue(Mode.ARM)
            require(issue(Mode.DRIVE, 90)['pwm'] > 0, name + ': drive was not active')
            tr = issue(mode, v, **inputs)
            stopped(tr, mask)
            stopped(issue(Mode.ARM), mask)
            stopped(issue(Mode.CLEAR, pull=3.5), mask)
            require(issue(Mode.CLEAR)['mode'] == Mode.OFF and issue(Mode.DRIVE, 100)['pwm'] == 0, 'Restart')
            faults[name] = tr['causes']
        issue(Mode.ARM)
        u = [issue(Mode.SAMPLE)['flags'] for _ in range(24)]
        require(any(k & 2 and not k & 4 for k in u) and u[-1] & 6 == 6, 'Valve lead interval')
        tr = issue(Mode.LISTEN)
        require(tr['flags'] & 8 and not tr['flags'] & 6, 'Pump still active in listening mode')
        for i in range(90):
            tr = issue(Mode.DRIVE, 160, reel=i * 12)
            if tr['faults']:
                break
        stopped(tr, 2048)
        faults['wheel_encoder'] = tr['causes']
    return {'watchdog_mcu_ms': timeout, 'damaged_or_old_frames_rejected': t['dropped'], 'fault_cases': faults}


def circuit_to_arm(cases):
    # Handoff at 50 Hz, retaining the actual ADC filter rather than the ideal bus.
    with (OUT / 'transients.csv').open() as f:
        records = list(csv.DictReader(f))
    answers = {}
    with Controller() as c:
        for row in cases:
            c.request(Mode.CLEAR, raw=sample())
            frames = [r for r in records if r['case'] == row['case'] and float(r['time_ms']) % 20 == 0]
            require(len(frames) == 5, 'Expected 5 SPICE resamples')
            t = None
            for v in frames:
                t = c.request(
                    Mode.ARM, raw=sample(bus=float(v['bus_adc_v']) * 11, current=float(v['line_a']))
                )
            fault = 4 * row['low_voltage'] + 8 * row['overcurrent']
            require(t['faults'] == fault, (row, t))
            answers[row['case']] = t['causes']
    return answers


def run_motion(case):
    p = Snake()
    rows = []
    mark = None
    n = {'mission': 950, 'curve': 360, 'jam': 260, 'wave': 570}[case]
    finished = 0
    with Controller() as c:
        for i in range(n):
            velocity, steer, gait = 0, 0, 0
            if i < 32:
                mode = Mode.OFF
            elif i < 45:
                mode = Mode.ARM
            elif case == 'mission' and i >= 275:
                mode = Mode.SAMPLE if i < 390 else Mode.LISTEN if i < 425 else Mode.RECOVER
            else:
                mode = Mode.DRIVE
                velocity = 175 if case == 'wave' else 140
                if case == 'curve':
                    steer = -2100
                if case == 'wave':
                    gait = 1
                if case == 'jam' and i >= 110:
                    p.alarms.add('jam')
            t = c.request(mode, velocity, steer, gait, p.raw())
            truth = p.truth()
            distance = math.hypot(t['x_mm'] - 1000 * truth[0], t['y_mm'] - 1000 * truth[1])
            rows.append(
                dict(
                    source='QEMU_SIL',
                    cmd=mode.name,
                    **{k: t[k] for k in FIELDS},
                    reference_x_m=round(truth[0], 6),
                    reference_y_m=round(truth[1], 6),
                    odometry_error_mm=round(distance, 3),
                    **p.state(),
                )
            )
            if case == 'mission' and i == 385:
                require(t['flags'] & 4 and t['ppm'] > 650, 'Sampling never started')
                view, png = thermal(reference_image(*p.vision(), p.clock))
                (OUT / 'thermal_reference.png').write_bytes(png)
                # 2.60 m is a separate operator-supplied range assumption.
                mark = localize(t, 2.60, view['spot']['bearing'], '模拟热靶 A')
                mark['test_reference_m'] = p.target.tolist()
                mark['test_error_m'] = round(math.hypot(mark['x'] - p.target[0], mark['y'] - p.target[1]), 3)
                require(mark['test_error_m'] < 0.20, 'Thermal projection error')
                (OUT / 'mark.json').write_text(json.dumps(mark, indent=2, ensure_ascii=False) + '\n')
            if case == 'mission' and i == 420:
                require(t['flags'] & 8 and not t['flags'] & 6, 'Listen interlock')
            if t['faults']:
                require(case == 'jam', (case, i, t['causes']))
                stopped(t, 1024)
                break
            if t['flags'] & 32:
                finished += 1
                if finished >= 30:
                    break
            p.advance(t)
    if case == 'mission':
        require(
            mark and finished >= 30 and t['payout_mm'] <= 5 and abs(t['x_mm']) < 60, 'Recovery did not finish'
        )
    if case == 'jam':
        require(t['faults'] & 1024 and i > 110 and t['pull_cn'] < 600, 'Blocked reel undetected')
    if case == 'curve':
        require(t['yaw_mdeg'] > 3000 and distance < 80, 'Turn/odometry direction')
    filename = OUT / (case + '.csv')
    with filename.open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    grades = inspect_log(filename)
    require(grades['longest_gap_ms'] == 20 and not t['dropped'], 'Serial discontinuity')
    return {
        'samples': len(rows),
        'max_forward_mm': max(r['x_mm'] for r in rows),
        'end_xy_mm': [t['x_mm'], t['y_mm']],
        'max_odom_error_mm': max(r['odometry_error_mm'] for r in rows),
        'max_tension_n': max(r['pull_cn'] for r in rows) / 100,
        'max_cable_mm': max(r['payout_mm'] for r in rows),
        'end_payout_mm': t['payout_mm'],
        'faults': t['causes'],
        'end_pwm': t['pwm'],
        'end_winch': t['winch'],
    }


def main():
    OUT.mkdir(exist_ok=True)
    summary = {
        'model': 'netduinoplus2',
        'firmware_sha256': hashlib.sha256((IMAGES / 'S1_B2_sil.elf').read_bytes()).hexdigest(),
        'qemu': subprocess.check_output([tool('qemu-system-arm'), '--version'], text=True).splitlines()[0],
        'dt_s': PERIOD,
        'source': 'QEMU + MuJoCo, synthetic sensors, no physical readings',
    }
    summary['link'] = uart_test()
    print(summary['link'], flush=True)
    summary['power_faults'] = circuit_to_arm(transients())
    profiles = fit(HERE / 'calibration_example.csv')
    require(abs(profiles['coefficients']['ppm']['offset'] - 10) < 1e-6, 'Calibration regression')
    (OUT / 'example_coefficients.json').write_text(json.dumps(profiles, indent=2) + '\n')
    for case in ('mission', 'curve', 'jam', 'wave'):
        summary[case] = run_motion(case)
        print(case, summary[case], flush=True)
    (OUT / 'verification.json').write_text(json.dumps(summary, indent=2, ensure_ascii=False) + '\n')


if __name__ == '__main__':
    main()
