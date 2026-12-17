# SPDX-License-Identifier: MIT
"""In-process mission ownership independent of the browser's WebSocket."""

import asyncio
import json
import logging
import re
import time
import uuid
from contextlib import ExitStack

from aiohttp import WSMsgType, web

GRACE = 120  # seconds to reconnect to a live mission
RETENTION = 300  # seconds to recover a missed terminal frame


class LiveRun:
    def __init__(self, cfg, resumable):
        self.cfg = cfg
        self.resumable = resumable
        self.peer = None
        self.stop = asyncio.Event()
        self.wake = asyncio.Event()
        self.update = asyncio.Event()
        self.frames = []
        self.retry_reason = ''
        self.timer = None
        self.done = False
        self.worker = None

    def attach(self, peer):
        if self.timer:
            self.timer.cancel()
            self.timer = None
        self.peer = peer
        self.wake.set()
        self.update.set()

    def detach(self, peer):
        if peer is not self.peer:
            return
        self.peer = None
        if not self.done:
            if self.resumable:
                self.timer = asyncio.get_running_loop().call_later(GRACE, self.cancel)
            else:
                self.cancel()
        self.wake.set()

    def cancel(self):
        self.stop.set()
        self.wake.set()

    def publish(self, frame):
        self.frames.append(
            json.dumps({**frame, 'seq': len(self.frames) + 1}, separators=(',', ':'), allow_nan=False)
        )
        self.update.set()

    async def wait_attached(self, game):
        if self.peer and not self.retry_reason:
            return
        if not await asyncio.to_thread(game.off):
            raise RuntimeError('中继暂停时未确认输出归零')
        while not self.stop.is_set() and (self.peer is None or self.retry_reason):
            self.wake.clear()
            await self.wake.wait()
        if self.stop.is_set() or game.k < 15 or (game.pilot and game.pilot.current is None):
            return
        # OFF de-arms the firmware. Restore the lease before the next (not
        # the previous) simulation tick. Do not reset physics or instrument history.
        await asyncio.to_thread(game.rearm)

    async def execute(self, factory, needs_decision, decide):
        game = None
        terminal = {'error': '任务初始化失败'}
        try:
            with ExitStack() as stack:
                game = await asyncio.to_thread(factory, self.cfg, stack)
                off = False
                try:
                    while not self.stop.is_set() and not game.outcome:
                        await self.wait_attached(game)
                        if self.stop.is_set():
                            break
                        start = time.monotonic()
                        if needs_decision(game):
                            game.event('model_wait', '全部节点 OFF · 等待 Bedrock')
                            self.publish(game.frame())
                            await decide(game, self.stop)
                            if game.outcome == 'model_error' and self.resumable:
                                self.retry_reason = game.detail
                                game.outcome = None
                                game.detail = ''
                                game.event('relay_wait', '模型调用中断 · 等待手动续接')
                                self.publish({**game.frame(), 'retry_reason': self.retry_reason})
                            continue
                        frame = await asyncio.to_thread(game.step)
                        if not frame['status']:
                            self.publish(frame)
                        await asyncio.sleep(max(0, 0.045 - (time.monotonic() - start)))
                    if not game.outcome:
                        game.finish('stopped', '任务已停止或续接窗口已到期')
                except Exception as exc:
                    logging.getLogger(__name__).exception('Mission execution failed')
                    game.finish('fault', '执行异常：' + str(exc)[:160])
                finally:
                    try:
                        off = await asyncio.to_thread(game.off)
                    except Exception:
                        logging.getLogger(__name__).exception('Unable to confirm OFF')
                terminal = {**game.frame(), 'off': off}
        except Exception as exc:
            logging.getLogger(__name__).exception('Mission setup or terminal telemetry failed')
            terminal = {'error': '任务服务异常：' + str(exc)[:160]}
        finally:
            if self.timer:
                self.timer.cancel()
            self.retry_reason = ''
            self.done = True
            try:
                self.publish(terminal)
            except (ValueError, TypeError):
                self.publish({'error': '任务已结束，但末帧遥测无法编码'})


class Relay:
    def __init__(self, factory, validate, needs_decision, decide):
        self.factory, self.validate, self.needs_decision, self.decide = (
            factory,
            validate,
            needs_decision,
            decide,
        )
        self.runs = {}

    async def shutdown(self, app):
        for run in self.runs.values():
            run.cancel()
        await asyncio.gather(*(r.worker for r in self.runs.values()), return_exceptions=True)

    def forget(self, token, run):
        if self.runs.get(token) is run:
            self.runs.pop(token)

    async def serve(self, req):
        if (
            req.host.split(':')[0] not in ('localhost', '127.0.0.1')
            or req.headers.get('Origin') != 'http://' + req.host
        ):
            raise web.HTTPForbidden()
        ws = web.WebSocketResponse(heartbeat=15, max_msg_size=16384)
        await ws.prepare(req)
        run = None
        listener = None
        try:
            hello = await ws.receive_json(timeout=8)
            resumable = isinstance(hello, dict) and 'ticket' in hello
            if resumable:
                token = hello['ticket']
                cursor = hello.get('after', 0)
                if (
                    not isinstance(token, str)
                    or not re.fullmatch('[0-9a-f]{32}', token)
                    or type(cursor) is not int
                    or cursor < 0
                ):
                    raise ValueError('无效的续接凭据或帧号')
            else:
                token = uuid.uuid4().hex
                cursor = 0
            run = self.runs.get(token)
            if run is None:
                if resumable and ('start' not in hello or cursor):
                    raise ValueError('原任务不存在或续接窗口已过期；未重新启动')
                if any(not r.done for r in self.runs.values()):
                    raise ValueError('另一场任务正在运行')
                cfg = self.validate(hello['start'] if resumable else hello)
                # Keep only the most recent completed run beside the new one.
                for old in list(self.runs)[:-1]:
                    self.runs.pop(old)
                run = LiveRun(cfg, resumable)
                self.runs[token] = run
                run.worker = asyncio.create_task(run.execute(self.factory, self.needs_decision, self.decide))
                loop = asyncio.get_running_loop()
                run.worker.add_done_callback(lambda _: loop.call_later(RETENTION, self.forget, token, run))
            if cursor > len(run.frames):
                raise ValueError('续接帧号超出任务记录')
            previous = run.peer
            run.attach(ws)
            if previous and previous is not ws:
                await previous.close()
            if resumable:
                await ws.send_json(
                    {'attached': token, 'available': len(run.frames), 'retry_reason': run.retry_reason}
                )

            async def control():
                try:
                    async for msg in ws:
                        if run.peer is not ws:
                            break
                        if msg.type == WSMsgType.TEXT:
                            if msg.data == 'stop':
                                run.cancel()
                            elif msg.data == 'retry' and run.retry_reason:
                                run.retry_reason = ''
                                run.wake.set()
                finally:
                    run.detach(ws)
                    run.update.set()

            listener = asyncio.create_task(control())
            while run.peer is ws and not ws.closed:
                while cursor < len(run.frames) and run.peer is ws:
                    await ws.send_str(run.frames[cursor])
                    cursor += 1
                if run.done or run.peer is not ws:
                    break
                run.update.clear()
                await run.update.wait()
        except (TimeoutError, TypeError, KeyError, ValueError) as exc:
            if not ws.closed:
                await ws.send_json({'error': str(exc)})
        except (ConnectionError, OSError):
            pass
        finally:
            if run:
                run.detach(ws)
            if listener:
                listener.cancel()
                await asyncio.gather(listener, return_exceptions=True)
            await ws.close()
        return ws
