# SPDX-License-Identifier: MIT
"""Paired replay on measured B03/B05 geometry; check against the independent four-MCU runs."""

import csv
import math
from collections import Counter

from docking import ModuleChannels, PROBES
from estimate import estimate
from experiment import pack_windows, profile_for, write_csv
from foam import CASES, HOLDOUT
from rig import ENDS, LENGTH, PERIOD, WINDOW, Rig, Scanner, arrays, request
from swap_check import OUT
from world import Instruments, Scenario


def trajectory(slot, first):
    rig = Rig(pod_layout=True, stations=(slot, 9, 13))
    frames = []
    with Scanner() as board:
        for k in range(round(LENGTH / PERIOD)):
            at = round(k * PERIOD, 4)
            cmd = request(at, profile_for('E', first))
            board_data = board.request(*cmd, raw=rig.raw())
            assert not board_data['faults'] and not board_data['dropped']
            frame = rig.record(board_data, at, cmd)
            frame['wind_ports'] = rig.ports(wind=True)
            rig.step(board_data, frame)
            frames.append(frame)
    return arrays(frames)


def main():
    OUT.mkdir(exist_ok=True, parents=True)
    channels = ModuleChannels(PROBES)
    middle = [round((t - WINDOW / 2) / PERIOD) for t in ENDS]
    observed = {}
    for slot in (3, 5):
        with (OUT / f'B{slot:02}.csv').open(encoding='utf-8-sig') as f:
            for row in csv.DictReader(f):
                observed[(slot, row['method'], int(row['seed']))] = row
    summary = Counter()
    changes = Counter()
    matched = 0
    for first in (1, -1):
        logs = {s: trajectory(s, first) for s in (3, 5)}
        for scene in (*CASES, *HOLDOUT, 'clean', 'common'):
            for side in (1,) if scene in ('clean', 'common') else (1, -1):
                start = 24 if scene in HOLDOUT else 0
                prototype = Scenario(scene, side, start)
                fields = {
                    s: (
                        prototype.medium.lookup(log['ports'], side)[..., 0],
                        prototype.medium.lookup(log['wind_ports'][middle], side)[..., 1:3],
                    )
                    for s, log in logs.items()
                }
                for seed in range(start, start + 24):
                    scene_data = Scenario(scene, side, seed)
                    answers = {}
                    for slot, log in logs.items():
                        device = Instruments(seed, len(log['time']))
                        gas, air = fields[slot]
                        excess = gas * scene_data.strength + (110.0 if scene == 'common' else 0.0)
                        raw = channels.encode(device.replay(excess, log['pump']), device)
                        windows = pack_windows(log, channels.calibrate(raw, device), device.ok)
                        wind = channels.wind(air, device.wind_error)
                        i = middle[0]
                        axis = log['links'][i, 0] - log['links'][i, 1]
                        ray = scene_data.camera(
                            log['ports'][i, 0], math.atan2(axis[1], axis[0]), log['head_yaw'][i]
                        )
                        for m in ('Ew', 'E'):
                            ans = estimate(m, windows[0], windows[1:], wind, ray)
                            result = ans['side']
                            answers[slot, m] = result
                            outcome = (
                                ('correct' if result == side else 'wrong' if result else 'abstain')
                                if scene_data.positive
                                else ('false_side' if result else 'quiet')
                            )
                            summary[slot, scene, m, outcome] += 1
                            ref = observed.get((slot, m, seed))
                            if scene == 'cross' and ref and side == int(ref['source_side']) and first == side:
                                assert result == int(ref['indicated']) and ans['reason'] == ref['reason']
                                if result:
                                    assert math.isclose(ans['hint_y_m'], float(ref['y_hint_m']), abs_tol=1e-7)
                                matched += 1
                    for m in ('Ew', 'E'):
                        changes[scene, m] += int(answers[3, m] != answers[5, m])
    assert matched == 12
    rows = []
    for slot, scene, m in sorted({key[:3] for key in summary}):
        rows.append(
            {
                'slot': slot,
                'scene': scene,
                'method': m,
                **{
                    s: summary[slot, scene, m, s]
                    for s in ('correct', 'wrong', 'abstain', 'false_side', 'quiet')
                },
                'paired_side_changes': changes[scene, m],
            }
        )
    write_csv(OUT / 'study.csv', rows)
    print('All 12 live runs matched; study saved:', len(rows), 'groups')


if __name__ == '__main__':
    main()
