# SPDX-License-Identifier: MIT
"""SIL interlock/observation regression. No Bedrock calls or external credentials required."""

import asyncio
import json
from contextlib import ExitStack
from unittest.mock import AsyncMock, patch

from model_pilot import MODEL, action
from playground import Game, needs_decision, request_decision


async def check():
    cfg = {'slot': 5, 'method': 'E', 'driver': 'haiku55', 'target': [1.4, -1.3], 'objects': []}
    with ExitStack() as stack:
        g = Game(cfg, stack)
        while not needs_decision(g):
            g.step()
        assert g.off() and g.board['mode'] == 0
        before = g.k
        obs = g.pilot.observation(g)
        assert not {'target', 'objects', 'signal', 'cfg', 'reference_side', 'world_pose'} & set(obs)
        stop = asyncio.Event()

        async def delayed(path, body):
            assert g.board['mode'] == 0 and not g.enabled.any()
            stop.set()
            await asyncio.Event().wait()

        with patch('model_pilot.api', delayed):
            await request_decision(g, stop)
        assert g.outcome == 'stopped' and g.k == before and g.pilot.current is None and g.off()
    with ExitStack() as stack:
        g = Game(cfg, stack)
        while not needs_decision(g):
            g.step()
        g.pilot.session = 'test-only'
        # A thirteenth decision must reach the provider; action validation still applies.
        g.pilot.log = [{'result':'动作到期'} for _ in range(12)]
        bad = {'action': 'drive', 'seconds': 7200, 'speed_mm_s': 150, 'steer_deg': 0, 'reason': 'invalid'}
        with patch('model_pilot.api', AsyncMock(return_value={'text': json.dumps(bad)})):
            await request_decision(g, asyncio.Event())
        assert len(g.pilot.log)==13 and g.outcome == 'model_error' and g.pilot.current is None and g.off()
    for invalid in (
        {'seconds': float('nan')},
        {'speed_mm_s': True},
        {'steer_deg': 4},
        {'x': 5},
        {'action': 'python'},
    ):
        try:
            action(json.dumps({**bad, 'seconds': 1, **invalid}))
        except ValueError:
            pass
        else:
            raise AssertionError(invalid)
    assert MODEL['variant'] == 'medium'
    print('PASS: cancellation while OFF, invalid action stays OFF, sensor-only envelope and lease limits.')


if __name__ == '__main__':
    asyncio.run(check())
