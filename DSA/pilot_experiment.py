# SPDX-License-Identifier: MIT
"""Paired real Bedrock and classical driver runs in the four-MCU playground."""

import argparse
import asyncio
import json
import time
from contextlib import ExitStack
from pathlib import Path

from playground import Game, needs_decision, request_decision

CASES = {
    'straight': ([1.7, 0.06], [], 'normal'),
    'side': ([1.4, -1.3], [], 'normal'),
    'occluded': ([3.4, 0.7], [{'kind': 'wall', 'xy': [1.5, -0.2], 'rot': 0}], 'normal'),
    'decoy': ([2.0, 0.4], [], 'decoy'),
    'absent': ([2.0, 0.4], [], 'absent'),
}
OUT = Path(__file__).parent / 'results/pilot'


async def run(case, driver, model=None):
    target, objects, signal = CASES[case]
    cfg = {'slot': 3, 'method': 'E', 'target': target, 'objects': objects, 'driver': driver, 'signal': signal}
    if model is not None and driver!='classic':
        cfg['model']=model
    with ExitStack() as stack:
        game = Game(cfg, stack)
        stopped = asyncio.Event()
        started = time.monotonic()
        try:
            while not game.outcome:
                if needs_decision(game):
                    await request_decision(game, stopped)
                    print(case, driver, game.k, game.outcome or game.pilot.current, flush=True)
                else:
                    game.step()
        finally:
            off = game.off()
        result = {
            'case': case,
            'driver': driver,
            'model': game.pilot.model if game.pilot else None,
            'reference_only': cfg,
            'status': game.outcome,
            'reason': game.detail,
            'sim_s': game.k * 0.02,
            'wall_s': round(time.monotonic() - started, 2),
            'off': off,
            'events': game.events,
            'decisions': game.pilot.log if game.pilot else [],
        }
    OUT.mkdir(parents=True, exist_ok=True)
    suffix=f'_{model.replace("/", "_")}' if 'model' in cfg else ''
    (OUT / f'{case}_{driver}{suffix}.json').write_text(
        json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) + '\n'
    )
    print(case, driver, result['status'], result['sim_s'], off, flush=True)


async def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('case', choices=CASES)
    cli.add_argument('--driver', choices=('model','model-vector','haiku55', 'haiku55-vector', 'classic', 'both'), default='both')
    cli.add_argument('--model', help='Bedrock chat ID from the sandbox /models endpoint')
    opt = cli.parse_args()
    for driver in ('haiku55', 'classic') if opt.driver == 'both' else (opt.driver,):
        await run(opt.case, driver,opt.model)


if __name__ == '__main__':
    asyncio.run(main())
