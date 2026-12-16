# SPDX-License-Identifier: MIT
"""Validate the estimator and, optionally, regenerate the full four-MCU experiments."""

import argparse
import json
from dataclasses import replace
from hashlib import sha256

import numpy as np
from blind import observe
from estimate import Window, estimate, reduce_window
from experiment import METHODS, grid_check, motion, scene_run, solve, write_csv
from online import trial
from rig import OUT, PROFILES, PROFILES_TO_BUILD, Scanner
from wire import Controller, Mode, sample
from world import Instruments, Scenario, field


def check_scan_trip():
    with Scanner() as head:
        for fault, raw, mode in [
            ('急停', sample(), Mode.ESTOP),
            ('传感器无效', sample(gas=b' Z 9x140\r\n'), Mode.SAMPLE),
        ]:
            head.request(Mode.ARM, raw=sample())
            for _ in range(50):
                frame = head.request(Mode.SAMPLE, gait=2, raw=sample())
            assert frame['joints'][0] and frame['flags'] & 4
            stopped = head.request(mode, gait=2 if mode == Mode.SAMPLE else 0, raw=raw)
            assert fault in stopped['causes'] and not any(stopped['joints']) and not stopped['flags']
            assert head.request(Mode.ARM, raw=sample())['mode'] == Mode.TRIP
            head.request(Mode.CLEAR, raw=sample())


def system_checks():
    OUT.mkdir(exist_ok=True)
    checks = {}
    steering = []
    # Keep both the saturated step and failed open-loop reversal as controls.
    jobs = [
        ('narrow', 'open', 1, 1, 0.21, 0),
        ('blank', 'clean', 1, 1, 0.45, 0),
        ('shadow', 'baffle', 1, 1, 0.45, 0),
        ('conflict', 'cross', 1, 1, 0.45, 6),
        ('loss', 'open', 1, 1, 0.45, 9),
        ('recover', 'open', 1, 1, 0.45, 0),
        ('step', 'cross', 1, 1, 0.45, 0),
        ('ramp', 'cross', 1, 1, 0.45, 0),
        ('ramp_opposite', 'cross', -1, 1, 0.45, 0),
        ('mirrored', 'cross', -1, -1, 0.45, 0),
        ('opposite', 'cross', -1, 1, 0.45, 0),
        ('other_first', 'cross', 1, -1, 0.45, 0),
        ('feedback', 'cross', 1, 1, 0.45, 0),
    ]
    check_scan_trip()
    for name, scene, reference, first, room, seed in jobs:
        kind = 'step' if name == 'step' else 'ramp' if name.startswith('ramp') else 'feedback'
        r = trial(
            Scenario(scene, reference, seed),
            first,
            room,
            OUT / 'closed_loop' if name == 'feedback' else None,
            kind,
            recover=name == 'recover',
        )
        t = r['estimate']
        expected = 0 if name in ('narrow', 'blank', 'shadow', 'conflict') else reference
        if t['side'] != expected or not r['final_outputs_zero']:
            raise AssertionError((name, r['events']))
        events = {code: at for at, code in r['events']}
        if kind == 'feedback':
            assert not r['servo_cap_s'], (name, r['peak_joint_nm'])
            if name == 'recover':
                assert 'cable_home' in events and r['end_payout_mm'] <= 5
            elif expected:
                assert (
                    'heading_reached' in events and 2.9 <= r['end_reference_heading_deg'] * expected <= 3.6
                ), (name, r['events'], r['end_reference_heading_deg'])
        checks[name] = {
            'scene': scene,
            'reference': reference if scene != 'clean' else 0,
            'first': first,
            'seed': seed,
            'space': room,
            'side': t['side'],
            'why': t['reason'],
            'frames_per_node': r['frames_per_node'],
            'heading_deg': r['end_heading_deg'],
            'reference_heading_deg': r['end_reference_heading_deg'],
            'end_payout_mm': r['end_payout_mm'],
            'end_xy_m': r['end_b02_xy_m'],
            'peak_nm': r['peak_joint_nm'],
            'cap_s': r['servo_cap_s'],
            'events': r['events'],
            'outputs_off': r['final_outputs_zero'],
        }
        print(
            name,
            t['reason'],
            t['side'],
            'yaw',
            r['end_heading_deg'],
            'peak Nm',
            round(r['peak_joint_nm'], 3),
            flush=True,
        )
        if scene == 'cross' and expected:
            steering.append(
                {
                    k: r[k]
                    for k in (
                        'turn',
                        'reference_side',
                        'first',
                        'frames_per_node',
                        'end_heading_deg',
                        'end_reference_heading_deg',
                        'peak_tension_n',
                        'peak_joint_nm',
                        'servo_cap_s',
                        'sampled_cap_s',
                    )
                }
            )
    (OUT / 'system_checks.json').write_text(json.dumps(checks, indent=2) + '\n')
    write_csv(OUT / 'steering.csv', steering)


def check():
    # A known affine field with an unknown offset for each instrument, a linear
    # per-channel drift and a common unmodelled temporal excursion at B.
    x = np.array([0.64, 0.27, -0.35, -0.77])
    y = np.array([0.11, -0.01, 0.003, 0.0])
    b = np.array([34.0, -20.0, 17.0, -51.0])
    slope = np.array([0.2, 0.5, -0.7, 0.12])
    ones = np.ones(4, bool)

    def state(t, sign):
        xy = np.stack([x, y * sign], axis=1)
        return Window(t, xy, 610 + xy @ np.array([45.0, -180.0]) + b + t * slope + 20 * (sign == -1), ones)

    start = state(0, 0)
    holds = (state(2, 1), state(5, -1), state(8, 1))
    a = estimate('D', start, holds)
    np.testing.assert_allclose(a['gradient'][1], -180.0, atol=1e-8)
    assert a['side'] == -1 and estimate('B', start, [start] * 3)['side'] == 0
    assert estimate('D', start, [replace(v, good=np.array([0, 1, 1, 1], bool)) for v in holds])['side'] == 0
    wind = np.tile([-0.08, 0.0], (4, 4, 1))
    wind[2, 0, 0] = -0.01
    assert estimate('E', start, holds, wind)['reason'] == 'wind_shear'
    # Gas field mirror and proper reflection of lateral wind.
    p = np.array([[0.56, 0.22, 0.04], [0.12, -0.13, 0.09]])
    values = field('cross').lookup(p)
    mirrored = field('cross').lookup(p * [1, -1, 1], -1)
    np.testing.assert_allclose(mirrored, values * [1, 1, -1, 1], atol=1e-8)
    for bad in ([1.7, 0.38, 0.12], [3.4, 0.0, 0.03]):
        try:
            field('baffle').lookup(bad)
        except ValueError:
            pass
        else:
            raise AssertionError('Invalid probe accepted')
    d = motion('aba_left')
    n = len(d['time'])
    model = Instruments(9, n)
    signal = Scenario('cross', -1, 9).stimulus(d['ports'])[0]
    stream = np.array([model.read(i, q, False if i == 0 else d['pump'][i - 1]) for i, q in enumerate(signal)])
    np.testing.assert_array_equal(stream, model.replay(signal, d['pump']))
    try:
        reduce_window(d['time'][::-1], d['xy'], stream, model.ok, d['pump'], 16.5)
    except ValueError:
        pass
    else:
        raise AssertionError('Out-of-order sampling accepted')
    image = sha256(Scanner.sil_image.read_bytes()).hexdigest()
    for name in PROFILES_TO_BUILD:
        info = json.loads((PROFILES / f'{name}.json').read_text())
        assert image == info['firmware_sha256']
        assert info['width_m'] < 0.36 and info['peak_command_nm'] < 3 and info['max_fk_error_mm'] < 10
    assert grid_check()['rms_delta_ppm'] < 2
    # This file contains neither scene/configuration keys nor truth positions.
    obs = json.loads((OUT / 'closed_loop.sensors.json').read_text())
    recorded = json.loads((OUT / 'closed_loop.json').read_text())
    assert (
        recorded['firmware_sha256'] == [image] + [sha256(Controller.sil_image.read_bytes()).hexdigest()] * 3
    )
    inferred = observe(obs)
    assert inferred['side'] == recorded['estimate']['side']
    np.testing.assert_allclose(inferred['profile'], recorded['estimate']['profile'], atol=1e-10)
    assert observe(obs, 'D')['side'] == -1 and observe(obs, 'E')['side'] == 1
    ref = scene_run(Scenario('cross', 1, 0), 'aba_left')
    np.testing.assert_allclose(inferred['gradient'], solve('E', ref)['gradient'], atol=1e-6)
    assert observe({**obs, 'wind_m_s': None})['reason'] == 'missing_wind'
    assert observe({**obs, 'bearing_rad': -0.3})['reason'] == 'conflict'
    assert observe({**obs, 'bearing_rad': None})['side'] == 1
    stats = json.loads((OUT / 'study.json').read_text())
    for rows in ('overall', 'holdout', 'crossed'):
        assert len(stats[rows]) == len(METHODS)
        for entry in stats[rows]:
            assert entry['correct'] + entry['wrong'] + entry['abstain'] == entry['positive']
    print(
        'Calibration drift, geometry, missing node, mirrored wind, solid mask, time alignment, grid refinement and blind replay passed.'
    )


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        '--systems', action='store_true', help='Rerun the four-node QEMU missions and trip tests'
    )
    if parser.parse_args().systems:
        system_checks()
    check()
