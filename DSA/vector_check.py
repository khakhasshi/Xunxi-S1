# SPDX-License-Identifier: MIT
"""No-model-call regression: exercise the 0x14 UART and the installed four sensor nodes."""

import json
from contextlib import ExitStack

import numpy as np
from playground import Game, needs_decision
from vector_pilot import VectorController, trajectory
from wire import Mode, sample


def check():
    cfg = {
        'slot': 5,
        'method': 'E',
        'driver': 'haiku55-vector',
        'target': [5.0, 1.0],
        'objects': [],
        'motion': 'wave',
    }
    angles = [8, -2, -9, 4, 2, -6, 3, -1, 2, -2, 1, 7, -6, 2, 5]
    drive = {
        'seconds': 2,
        'joints_deg': angles,
        'wheel_pwm': [260, 320, 380, 440],
        'winch_mm_s': 85,
        'sensors': {'gas': [], 'wind': ['B05'], 'thermal': False, 'range': ['rear']},
    }
    sense = {
        **drive,
        'seconds': 3,
        'wheel_pwm': [0] * 4,
        'winch_mm_s': 0,
        'sensors': {'gas': ['B05', 'B13'], 'wind': ['B09'], 'thermal': True, 'range': ['front']},
    }
    with ExitStack() as stack:
        g = Game(cfg, stack)
        while not needs_decision(g):
            g.step()
        cmd = trajectory(
            json.dumps({'action': 'actuate', 'reason': '四轮和采样选择验收', 'frames': [drive, sense]}),
            g.r.names,
            True,
        )
        pilot = g.pilot
        pilot.current = cmd
        pilot.first = g.k + 1
        pilot.log.append({'decision': cmd})
        start = g.r.d.qpos[g.r.q[:15]].copy()
        for _ in range(90):
            g.tick()
        assert (
            g.board['joints'] == [int(q * 1000) for q in angles]
            and g.board['wheel_pwm'] == drive['wheel_pwm']
        )
        assert g.board['winch'] == 85 and not any(g.enabled)
        assert np.max(abs(g.r.d.qpos[g.r.q[:15]] - start)) > 0.05
        assert pilot.feedback['front_sectors_m'] is None and set(pilot.feedback['wind_m_s']) == {'B05'}
        assert pilot.feedback['accepted_wheel_pwm'] == drive['wheel_pwm']
        for _ in range(145):
            g.tick()
        assert (
            not g.outcome
            and g.board['wheel_pwm'] == [0] * 4
            and g.enabled.tolist() == [False, True, False, True]
        )
        assert set(pilot.feedback['wind_m_s']) == {'B09'} and pilot.feedback['front_sectors_m'] is not None
        while not needs_decision(g):
            g.tick()
        assert g.off() and not any(g.board['wheel_pwm'])
        for invalid in [
            {**sense, 'wheel_pwm': [10, 0, 0, 0]},
            {**drive, 'joints_deg': [29] * 15},
            {**drive, 'sensors': {**drive['sensors'], 'gas': ['B03']}},
        ]:
            try:
                trajectory(
                    json.dumps({'action': 'actuate', 'reason': 'invalid', 'frames': [invalid]}),
                    g.r.names,
                    True,
                )
            except ValueError:
                pass
            else:
                raise AssertionError('Invalid direct frame was accepted')
    with VectorController() as board:
        board.request(Mode.ARM, raw=sample())
        extremes = [38000, 28000, -38000] * 5
        for _ in range(76):
            state = board.request(Mode.ARM, raw=sample(), targets=(extremes, [0] * 4, 0))
        assert state['joints'] == extremes and not state['faults']
        targets = ([0] * 15, [200, 300, 400, 500], 100)
        for _ in range(8):
            board.request(Mode.DRIVE, raw=sample(), targets=targets)
        bad = board.request(Mode.DRIVE, raw=sample(), targets=([0] * 15, [601, 0, 0, 0], 0))
        assert (
            bad['mode'] == Mode.TRIP
            and bad['wheel_pwm'] == [0] * 4
            and bad['winch'] == 0
            and not any(bad['joints'])
        )
    print(
        'PASS: 15 joint targets reached, four distinct PWM and reel read back; B05/B13 alone pumped; invalid vector trips all outputs.'
    )


if __name__ == '__main__':
    check()
