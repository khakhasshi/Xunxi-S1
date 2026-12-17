# SPDX-License-Identifier: MIT
"""Local live version of the S1 experiment desk. Each run owns exactly four QEMU processes."""

import argparse
import asyncio
import json
import logging
import tempfile
import threading
import webbrowser
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np
from aiohttp import WSMsgType, web
from online import trial
from docking import fixture
from replay import NICKNAMES, compact, contrasts, display_sample, scenario_for
from rig import ENDS, OUT, ROOT, arrays

logger = logging.getLogger(__name__)


def configuration(options):
    if not isinstance(options, dict) or set(options)-{'dock','method'} != {
        'scene',
        'side',
        'first',
        'sample',
        'width',
        'recover',
    }:
        raise ValueError('无效的演练参数')
    dock=options.get('dock',0)
    if type(dock) is not int or dock not in (0,3,5) or options.get('method','E') not in ('E','Ew'):
        raise ValueError('无效的载荷配置或估计器')
    if options['scene'] not in NICKNAMES or type(options['recover']) is not bool:
        raise ValueError('场景或回撤模式无效')
    if any(type(options[k]) is not int for k in ('side', 'first', 'sample', 'width')):
        raise ValueError('请输入有效的整数参数')
    if (
        options['side'] not in (-1, 1)
        or options['first'] not in (-1, 1)
        or options['sample'] not in (0, 6, 9)
    ):
        raise ValueError('方向或采样配置无效')
    if not 100 <= options['width'] <= 1500:
        raise ValueError('净宽应在 100 至 1500 mm 之间')
    return scenario_for(options['scene'], options['side'], options['sample'])


def execute_trial(options, send, stop):
    case = configuration(options)

    def view(rows, holds, wind, ray, answer, events):
        row = rows[-1]
        history = arrays(rows)
        sample = display_sample(history['ppm'], history['ok'])
        frame = {
            'time': row['time'],
            'sample': sample,
            'pose': row['pose'],
            'links': np.rint(row['links'] * 1000).astype(int).tolist(),
            'nodes': np.rint(row['ports'][:, :2] * 1000).astype(int).tolist(),
            'xy': np.rint(row['xy'] * 1000).astype(int).tolist(),
            'yaw': round(float(np.degrees(row['yaw'])), 2),
            'payout': row['roll_mm'],
            'wind': np.asarray(wind).round(5).tolist(),
            'ray': ray,
            'events': events,
            'delta': contrasts(holds),
        }
        if answer and row['time'] == ENDS[-1]:
            frame['result'] = compact(answer)
        send(json.dumps(frame, allow_nan=False, separators=(',', ':')))

    logs = ROOT / 'logs'
    logs.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='lab-', dir=logs) as folder:
        stem = Path(folder) / 'session'
        run = trial(
            case,
            options['first'],
            options['width'] * 0.001,
            stem,
            recover=options['recover'],
            on_view=view,
            stop=stop,
            dock_fixture=fixture(options['dock']) if options.get('dock') else None,
            method=options.get('method','E'),
            on_inventory=lambda sites,modules:send(json.dumps({'sites':sites,'inventory':modules})),
        )
        binary = BytesIO()
        with ZipFile(binary, 'w', compression=ZIP_DEFLATED) as z:
            for p in sorted(stem.parent.glob('session.*')):
                z.write(p, p.name)
        send(binary.getvalue())
        send(
            json.dumps(
                {
                    'end': True,
                    'result': compact(run['estimate']),
                    'events': run['events'],
                    'frames': run['frames_per_node'],
                    'neutral': run['final_outputs_zero'],
                    'peak': run['peak_joint_nm'],
                    'heading': run['end_heading_deg'],
                },
                allow_nan=False,
            )
        )


def create_app():
    app = web.Application()
    occupied = asyncio.Lock()

    async def home(request):
        template = await asyncio.to_thread((OUT / 'S1_DSA_lab.html').read_text)
        page = template.replace('<html lang="zh-CN">', '<html lang="zh-CN" data-stream="true" data-docks="true">', 1)
        return web.Response(text=page, content_type='text/html', headers={'Cache-Control': 'no-store'})

    async def run(request):
        if (
            request.host.split(':', 1)[0] not in ('127.0.0.1', 'localhost')
            or request.headers.get('Origin') != 'http://' + request.host
        ):
            raise web.HTTPForbidden()
        ws = web.WebSocketResponse(heartbeat=10, max_msg_size=2048)
        await ws.prepare(request)
        stop = threading.Event()
        loop = asyncio.get_running_loop()
        stream = asyncio.Queue()

        def send(data):
            loop.call_soon_threadsafe(stream.put_nowait, data)

        async def transmit():
            while (value := await stream.get()) is not None:
                if isinstance(value, bytes):
                    await ws.send_bytes(value)
                else:
                    await ws.send_str(value)

        async def listen():
            try:
                async for msg in ws:
                    if msg.type != WSMsgType.TEXT or msg.data == 'stop':
                        break
            finally:
                stop.set()

        try:
            payload = await ws.receive_json(timeout=5)
            configuration(payload)
            if occupied.locked():
                raise ValueError('已有闭环试验在运行，请待其结束后重试。')
            async with occupied:
                receiver = asyncio.create_task(listen())
                sender = asyncio.create_task(transmit())
                try:
                    await asyncio.to_thread(execute_trial, payload, send, stop)
                finally:
                    stop.set()
                    receiver.cancel()
                    await asyncio.gather(receiver, return_exceptions=True)
                    await stream.put(None)
                    await sender
        except (TimeoutError, TypeError, ValueError, OSError, RuntimeError, EOFError, ArithmeticError) as exc:
            if not ws.closed:
                logger.warning('DSA experiment: %s', exc)
                await ws.send_json({'error': str(exc) or '模拟器未响应'})
        finally:
            stop.set()
            await ws.close()
        return ws

    app.router.add_get('/', home)
    app.router.add_get('/trial', run)
    return app


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--port', type=int, default=8770)
    cli.add_argument('--open', action='store_true')
    args = cli.parse_args()
    app = create_app()
    if args.open:

        async def launch(app):
            asyncio.get_running_loop().call_later(0.5, webbrowser.open, f'http://127.0.0.1:{args.port}/')

        app.on_startup.append(launch)
    web.run_app(app, host='127.0.0.1', port=args.port)


if __name__ == '__main__':
    main()
