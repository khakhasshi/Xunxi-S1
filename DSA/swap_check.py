# SPDX-License-Identifier: MIT
"""Re-run interchangeable payload checks: actual boot frames, blind replay, motion and export labels."""

import argparse
import csv
import json
import tempfile
from contextlib import ExitStack
from pathlib import Path

from blind import observe
from docking import PROBES, enumerate_nodes, fixture, rom, start_node
from experiment import write_csv
from online import trial
from rig import ROOT
from wire import Mode, sample
from world import Scenario

OUT = ROOT / 'results/swap'


def rejection_checks():
    uid = [p.uid for p in PROBES]
    cases = {
        'missing': fixture(3)[:2],
        'duplicate_slot': [(3, uid[0]), (3, uid[1]), (13, uid[2])],
        'duplicate_rom': [(3, uid[0]), (9, uid[0]), (13, uid[2])],
        'drive_station': [(6, uid[0]), (9, uid[1]), (13, uid[2])],
        'bad_crc': [(3, uid[0][:-1] + bytes([uid[0][-1] ^ 1])), (9, uid[1]), (13, uid[2])],
        'unknown_rom': [(3, rom(104)), (9, uid[1]), (13, uid[2])],
    }
    rows = []
    for label, bus in cases.items():
        with ExitStack() as stack:
            nodes = [stack.enter_context(start_node(slot, device)) for slot, device in bus]
            try:
                enumerate_nodes(nodes)
            except ValueError as exc:
                reason = str(exc)
            else:
                raise AssertionError(f'{label} enabled')
            # No motion command has been issued. Confirm all armed flags are clear.
            for node in nodes:
                frame = node.request(Mode.OFF, raw=sample())
                assert frame['mode'] == 0 and not frame['flags'] and not frame['pwm']
        rows.append({'fault': label, 'reason': reason, 'outputs_off': True})
    write_csv(OUT / 'rejections.csv', rows)


def compare(slot):
    rows = []
    for seed, side, first in [(0, 1, 1), (9, -1, -1), (6, 1, 1)]:
        for method in ('Ew', 'E'):
            with tempfile.TemporaryDirectory() as tmp:
                stem = Path(tmp) / 'trial'
                result = trial(
                    Scenario('cross', side, seed),
                    first,
                    output=stem,
                    method=method,
                    dock_fixture=fixture(slot),
                )
                sites = ['H00', f'B{slot:02}', 'B09', 'B13']
                obs = json.loads(stem.with_suffix('.sensors.json').read_text())
                assert obs['sites'] == sites and observe(obs, method) == result['estimate']
                with stem.with_suffix('.csv').open(encoding='utf-8-sig') as stream:
                    columns = csv.DictReader(stream).fieldnames
                assert [k[:-4] for k in columns if k.endswith('_ppm')] == sites
            manifest = result['dock_inventory']
            assert [m['rom'] for m in manifest] == [p.uid.hex() for p in PROBES]
            decision = result['estimate']
            rows.append(
                {
                    'slot': slot,
                    'uid': manifest[0]['rom'],
                    'gain': manifest[0]['ppm_gain'],
                    'zero_counts': manifest[0]['ppm_zero'],
                    'method': method,
                    'seed': seed,
                    'source_side': side,
                    'indicated': decision['side'],
                    'reason': decision['reason'],
                    'x_neutral_m': round(obs['windows'][0]['estimated_xy_m'][1][0], 4),
                    'y_hint_m': decision['hint_y_m'],
                    'lever_m': decision['lateral_lever_m'],
                    'max_fk_error_mm': round(result['max_fk_error_mm'], 3),
                    'frames': result['frames_per_node'],
                    'outputs_off': result['final_outputs_zero'],
                }
            )
            if seed == 0 and method == 'E':
                (OUT / f'B{slot:02}_sensors.json').write_text(json.dumps(obs, indent=2) + '\n')
            print(slot, method, seed, decision['side'], decision['reason'], flush=True)
    write_csv(OUT / f'B{slot:02}.csv', rows)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('case', choices=('B03', 'B05', 'reject'))
    args = cli.parse_args()
    OUT.mkdir(exist_ok=True, parents=True)
    if args.case == 'reject':
        rejection_checks()
    else:
        compare(int(args.case[1:]))
