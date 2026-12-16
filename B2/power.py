# SPDX-License-Identifier: MIT
"""Compare the reduced real-time line model with an independent ngspice transient."""

import csv
import json
import math
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from tools import HERE, tool

HW = HERE / 'hardware'
SPEC = json.loads((HW / 'power.json').read_text())
OUT = HERE / 'results'


def resistance(length, temp):
    return SPEC['source_and_connectors_ohm'] + 2 * length * SPEC['copper_ohm_per_m_20c'] * (
        1 + 0.00393 * (temp - 20)
    )


class Tether:
    """All copper remains in circuit, even on the drum. A separate roller measures payout."""

    def __init__(self):
        self.length = SPEC['fixed_length_m']
        self.paid = self.velocity = self.load = 0.0
        self.radius = self.drum_rpm = self.torque = 0.0
        self.tension = SPEC['preload_n']
        self.bus = SPEC['source_v']
        self.amps = 0.32
        self.loss = 0.0
        self.r = resistance(self.length, SPEC['temperature_c'])
        self.counts_per_m = 1000 * SPEC['counts_per_turn'] / (math.pi * SPEC['meter_diameter_mm'])
        self.step(0.0, 0.0, 0.0, 0.32, 0.0)

    def step(self, reach, radial_speed, winch_mm_s, amps, dt, *, jam=False, sag=False):
        # Positive speed pays out. The spring/damper represents slack take-up and
        # a compliant guide, not the axial modulus or breaking force of copper.
        speed = 0 if jam else winch_mm_s * 0.001
        self.velocity += (speed - self.velocity) * (1 - math.exp(-dt / 0.075))
        if jam or (self.paid <= 0 and self.velocity < 0) or (self.paid >= self.length and self.velocity > 0):
            self.velocity = 0.0
        self.paid = min(self.length, max(0.0, self.paid + self.velocity * dt))
        gap = reach - self.paid
        self.tension = max(
            0.0,
            SPEC['preload_n']
            + SPEC['load_n_per_m'] * self.paid
            + SPEC['stiffness_n_per_m'] * gap
            + SPEC['damping_ns_per_m'] * (radial_speed - self.velocity),
        )
        od = SPEC['cable_od_mm'] * 0.001
        turns = int(SPEC['reel_width_mm'] / SPEC['cable_od_mm'])
        radius = 0.0005 * SPEC['reel_core_mm'] + od / 2
        left = self.length - self.paid
        while left > turns * 2 * math.pi * radius:
            left -= turns * 2 * math.pi * radius
            radius += od
        self.radius = radius
        self.drum_rpm = self.velocity * 30 / (math.pi * radius)
        self.torque = radius * self.tension
        self.amps = amps
        self.bus = max(0.0, (18.0 if sag else SPEC['source_v']) - amps * self.r)
        self.loss = amps * amps * self.r


def transients():
    OUT.mkdir(exist_ok=True)
    cases = [
        ('bench', 3, 25, 1.8),
        ('nominal', 10, 35, 1.8),
        ('hot', 10, 65, 2.25),
        ('overload', 10, 35, 2.8),
        ('long', 20, 35, 1.8),
    ]
    summary = []
    traces = []
    template = (HW / 'supply.cir').read_text()
    for name, length, temp, peak in cases:
        vals = {
            'VIN': SPEC['source_v'],
            'LEN': length,
            'DEG': temp,
            'RPER': SPEC['copper_ohm_per_m_20c'],
            'RS': SPEC['source_and_connectors_ohm'],
            'LU': SPEC['loop_uh_per_m'],
            'CN': SPEC['cable_nf_per_m'],
            'BULK': SPEC['bulk_uf'],
            'ESR': SPEC['bulk_esr_ohm'],
            'PEAK': peak,
        }
        lines = template.splitlines()
        i = next(j for j, s in enumerate(lines) if s.startswith('.param VIN='))
        lines[i] = '.param ' + ' '.join(f'{key}={v:g}' for key, v in vals.items())
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'supply.cir'
            path.write_text('\n'.join(lines) + '\n')
            p = subprocess.run(
                [tool('ngspice'), '-b', path.name],
                cwd=d,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                check=False,
                timeout=20,
            )
            if p.returncode or not (Path(d) / 'supply.dat').exists():
                raise RuntimeError(p.stdout)
            t, bus, adc, current = np.loadtxt(Path(d) / 'supply.dat', skiprows=1).T
        steady = (t > 0.039) & (t < 0.044)
        estimate = vals['VIN'] - resistance(length, temp) * peak
        error = abs(bus[steady].mean() - estimate)
        if error > 0.005 or np.max(abs(bus[steady] - 11 * adc[steady])) > 0.005:
            raise AssertionError(f'{name}: circuit and line model disagree')
        item = {
            'case': name,
            'length_m': length,
            'temp_c': temp,
            'step_a': peak,
            'min_v': round(bus.min(), 5),
            'min_adc_v': round(adc.min(), 6),
            'loss_w': round(peak**2 * resistance(length, temp), 3),
            'dc_error_mv': round(1000 * error, 3),
            'low_voltage': bool(bus.min() < SPEC['input_min_v']),
            'overcurrent': bool(current.max() >= SPEC['input_limit_a']),
        }
        summary.append(item)
        for ms in np.arange(0, 85.01, 0.2):
            traces.append(
                (name, round(ms, 3), *(round(np.interp(ms / 1000, t, v), 7) for v in (bus, adc, current)))
            )
        print(name, 'Vmin', item['min_v'], 'V, peak line loss', item['loss_w'], 'W')
    with (OUT / 'power.csv').open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=summary[0].keys())
        w.writeheader()
        w.writerows(summary)
    with (OUT / 'transients.csv').open('w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['case', 'time_ms', 'bus_v', 'bus_adc_v', 'line_a'])
        w.writerows(traces)
    return summary


if __name__ == '__main__':
    transients()
