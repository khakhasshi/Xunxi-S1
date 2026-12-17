# SPDX-License-Identifier: MIT
"""Real WebSocket and four-QEMU continuation regression, no paid inference."""

import asyncio
import json
import struct
import uuid
from unittest.mock import patch

from aiohttp import ClientSession
from aiohttp.test_utils import TestServer
from playground import Game, create_app


async def check():
    async with TestServer(create_app()) as server, ClientSession() as client:
        url = str(server.make_url('/mission'))
        origin = url.removesuffix('/mission')
        cfg = {'slot': 5, 'method': 'E', 'driver': 'haiku55-vector', 'target': [1.4, -1.3], 'objects': []}
        ticket = uuid.uuid4().hex

        async def connect(after, start=None, token=ticket):
            ws = await client.ws_connect(url, origin=origin)
            await ws.send_json({'ticket': token, 'after': after, **({'start': start} if start else {})})
            return ws

        calls = 0

        async def model(path, body):
            nonlocal calls
            if path == '/api/session':
                return {'id': 'relay-test', 'model': body['model']}
            calls += 1
            if calls == 1:
                raise TimeoutError('test-only provider outage')
            frame = {
                'seconds': 8,
                'joints_deg': [38, 0, -38] * 5,
                'wheel_pwm': [0] * 4,
                'winch_mm_s': 0,
                'sensors': {'gas': ['B05'], 'wind': [], 'thermal': True, 'range': ['front']},
            }
            return {'text': json.dumps({'action': 'actuate', 'reason': '量程与续接验证', 'frames': [frame]})}

        with patch('model_pilot.api', model):
            ws = await connect(0, cfg)
            assert (await ws.receive_json())['attached'] == ticket
            seq = 0

            async def next_frame(sock):
                nonlocal seq
                frame = await sock.receive_json(timeout=10)
                assert frame['seq'] == seq + 1, frame
                seq += 1
                return frame

            while not (await next_frame(ws)).get('retry_reason'):
                pass
            await ws.close()
            ws = await connect(seq)
            assert (await ws.receive_json())['retry_reason'] and calls == 1
            await ws.send_str('retry')
            while True:
                frame = await next_frame(ws)
                if frame['pilot']['ack']['joints_deg'][0] > 32.767:
                    break
            await ws.close()
            await asyncio.sleep(0.15)  # longer than a frame batch: exercise OFF + ARM
            ws = await connect(seq)
            assert (await ws.receive_json())['attached'] == ticket
            while True:
                frame = await next_frame(ws)
                if frame['pilot']['ack']['joints_deg'][0] == 38:
                    break
            assert frame['pilot']['ack']['joints_deg'][2] == -38 and calls == 2
            await ws.send_str('stop')
            while not (frame := await next_frame(ws))['status']:
                pass
            assert frame['status'] == 'stopped' and frame['off']
            await ws.close()
            ws = await connect(seq - 1)
            assert (await ws.receive_json())['attached'] == ticket and (await ws.receive_json()) == frame
            await ws.close()
            ws = await connect(0, token=uuid.uuid4().hex)
            assert '不存在' in (await ws.receive_json())['error']
            await ws.close()
        # An unexpected packing/driver exception is returned as a sequenced terminal,
        # rather than tearing down the socket and leaving the UI stuck.
        with patch.object(Game, 'step', side_effect=struct.error('test-only packing failure')):
            ws = await connect(0, {**cfg, 'driver': 'classic'}, uuid.uuid4().hex)
            await ws.receive_json()
            end = await ws.receive_json(timeout=8)
            assert end['status'] == 'fault' and end['off'] and 'packing failure' in end['detail']
            await ws.close()
    print(
        'PASS: model retry, reconnect during ±38° motion, contiguous replay, terminal recovery, fault delivery.'
    )


if __name__ == '__main__':
    asyncio.run(check())
