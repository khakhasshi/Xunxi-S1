# SPDX-License-Identifier: MIT
"""Local ground station. The embedded endpoint is QEMU unless --serial is explicit."""

import argparse
import asyncio
import csv
import json
import math
import threading
from collections import deque
from datetime import UTC, datetime
from io import BytesIO, StringIO
from pathlib import Path
from time import monotonic
from zipfile import ZIP_DEFLATED, ZipFile

from aiohttp import WSMsgType, web
from sensors import (
    corrected,
    head_inputs,
    localize,
    reference_image,
    thermal,
    tlinear,
    visible_reference,
)
from tools import HERE
from wire import FIELDS, Controller, Mode

ASSETS = HERE / 'station'
ARRAY_LAB = HERE.parent / 'DSA' / 'results' / 'S1_DSA_lab.html'
MODE_NAMES = ['未使能', '待命', '行进', '采样', '静听', '回收', '故障锁定', '复位', '急停']
ALARM_NAMES = {
    'sag': '欠压',
    'pull': '过张力',
    'imu': 'IMU 断开',
    'leak': '漏水',
    'jam': '卷盘卡滞',
    'stop': '急停回路',
    'overcurrent': '过流',
    'link': '串口中断',
    'gas': '气体帧损坏',
    'sht': '温湿度 CRC',
}
OFF = (Mode.OFF, 0, 0, 0)


class Mission:
    def __init__(self, options):
        self.options = options
        self.sim = not options.serial
        self.has_lab = self.sim and ARRAY_LAB.is_file()
        self.source = 'QEMU_SIL' if self.sim else 'STM32_BENCH'
        self.coeff = (
            json.loads(options.calibration.read_text())['coefficients'] if options.calibration else {}
        )
        self.closed = threading.Event()
        self.lock = threading.RLock()
        self.observers = 0
        self.operator = None
        self.last_input = 0.0
        self.cmd = OFF
        self.demo = None
        self.test = None
        self.state = {}
        self.heat = None
        self.last_frame = None
        self.visible = None
        self.sound_dbfs = None
        self.frame_no = 0
        self.markers = []
        self.snapshots = {}
        self.route = [[0, 0]]
        self.trace = deque(maxlen=360)
        self.log = deque(maxlen=90000)
        self.events = deque(maxlen=500)
        self.session = datetime.now(UTC).strftime('S1-%Y%m%d-%H%M%S')
        self.error = None
        self.worker = threading.Thread(target=self.run, daemon=True)

    def event(self, word):
        self.events.appendleft([self.state.get('ms', 0), word])

    def release(self, who):
        with self.lock:
            if self.operator is who:
                self.operator = None
                self.demo = None
                self.test = None
                if self.cmd[0] != Mode.ESTOP:
                    self.cmd = OFF
                self.event('操作端离线 · 解除使能')

    def marker(self, label, range_m, angle):
        if len(self.markers) >= 128:
            raise ValueError('当前任务已达到 128 个标记')
        if not self.state or self.error:
            raise ValueError('遥测未就绪')
        if angle is None:
            spot = (self.heat or {}).get('spot')
            if not spot:
                raise ValueError('没有可用热斑方位，请填写手动方位')
            angle = spot['bearing']
        mark = localize(self.state, float(range_m), float(angle), label)
        mark.update(id=len(self.markers) + 1, source=self.source, peak=(self.heat or {}).get('peak'))
        self.markers.append(mark)
        if self.last_frame:
            self.snapshots[f'cue-{mark["id"]:03d}.png'] = self.last_frame
        if self.visible:
            self.snapshots[f'cue-{mark["id"]:03d}.jpg'] = self.visible
        mark['rms_dbfs'] = self.sound_dbfs
        self.event('记录线索：' + mark['label'])

    def handle(self, who, msg):
        action = msg.get('action')
        with self.lock:
            if action == 'stop':
                self.cmd = (Mode.ESTOP, 0, 0, 0)
                self.demo = None
                self.test = None
                self.last_input = monotonic()
                self.event('收到急停指令')
                return
            if self.operator is not who:
                raise ValueError('另一窗口正在控制，本窗口只读')
            if action == 'control':
                op = Mode(msg['mode'])
                v = int(msg['speed'])
                a = int(msg['steer'])
                g = int(msg['gait'])
                if op not in (Mode.OFF, Mode.ARM, Mode.DRIVE, Mode.RECOVER, Mode.SAMPLE, Mode.LISTEN):
                    raise ValueError('无效指令')
                if not (-140 <= v <= 220 and abs(a) <= 3000 and g in (0, 1)):
                    raise ValueError('指令超出范围')
                self.last_input = monotonic()
                if self.cmd[0] in (Mode.ESTOP, Mode.CLEAR):
                    return
                if self.demo is None:
                    self.cmd = (op, v, a, g) if op == Mode.DRIVE else (op, 0, 0, 0)
            elif action == 'release':
                self.demo = None
                self.test = None
                if self.cmd[0] != Mode.ESTOP:
                    self.cmd = OFF
            elif action == 'clear':
                if self.state.get('faults'):
                    self.cmd = (Mode.CLEAR, 0, 0, 0)
                    self.demo = None
                    self.test = None
                    self.last_input = monotonic()
            elif action == 'mark':
                self.marker(msg['label'], msg['distance'], msg.get('bearing'))
            elif action == 'demo' and self.sim:
                if self.state.get('faults') or self.state.get('mode') != Mode.OFF:
                    raise ValueError('请先解除使能和故障')
                self.demo = 0
                self.test = None
                self.last_input = monotonic()
                self.event('开始仿真演练')
            elif action == 'inject' and self.sim:
                key = msg['fault']
                if key not in ALARM_NAMES:
                    raise ValueError('未知故障')
                if key == 'link' and self.state.get('mode', 0) in (0, 6):
                    raise ValueError('使能后再测试通信中断')
                self.test = (key, monotonic() + (0.36 if key == 'link' else 1.6))
                self.event('仿真注入：' + ALARM_NAMES[key])
            else:
                raise ValueError('当前来源不支持该操作')

    def demo_command(self):
        i = self.demo
        self.demo += 1
        if i < 30:
            return (Mode.ARM, 0, 0, 0)
        if i < 270:
            return (Mode.DRIVE, 150, -1500 if i < 165 else 0, 0)
        if i < 395:
            return (Mode.SAMPLE, 0, 0, 0)
        if i == 415 and (self.heat or {}).get('spot'):
            try:
                self.marker('演练热靶', 2.55, None)
            except ValueError as e:
                self.event(str(e))
        if i < 480:
            return (Mode.LISTEN, 0, 0, 0)
        if i < 1050 and not self.state.get('flags', 0) & 32:
            return (Mode.RECOVER, 0, 0, 0)
        self.event('演练结束 · 检查轨迹和剩余缆长')
        self.demo = None
        self.cmd = OFF
        return OFF

    def vision(self, plant):
        if self.sim:
            rgb = visible_reference(*plant.vision())
            # Numeric instrument stimulus only; no sound recording or playback.
            level = round(
                -64
                + 1.7 * math.sin(2 * plant.clock)
                + 21 * bool(self.state.get('flags', 0) & 4)
                + 0.14 * abs(self.state.get('speed', 0)),
                1,
            )
        else:
            rgb, level = head_inputs(self.options.head)
        try:
            if self.sim:
                frame = reference_image(*plant.vision(), plant.clock)
            elif self.options.thermal:
                from time import time

                if time() - self.options.thermal.stat().st_mtime > 1.0:
                    raise ValueError('Stale frame')
                frame = tlinear(self.options.thermal)
            else:
                raise ValueError('No TLinear source')
            result, png = thermal(corrected('thermal_c', frame, self.coeff))
        except (ValueError, OSError):
            result, png = None, None
        with self.lock:
            self.heat, self.last_frame = result, png
            self.visible = rgb
            self.sound_dbfs = level
            self.frame_no += 1

    def run(self):
        try:
            plant = None
            if self.sim:
                from plant import Snake

                plant = Snake()
            with Controller(self.options.serial) as link:
                self.event('QEMU 固件已启动' if self.sim else '串口已连接')
                while not self.closed.is_set():
                    begin = monotonic()
                    if (
                        self.sim
                        and not self.observers
                        and self.cmd[0] == Mode.OFF
                        and self.state.get('mode') in (Mode.OFF, Mode.TRIP)
                    ):
                        self.closed.wait(0.08)
                        continue
                    with self.lock:
                        if begin - self.last_input > 0.3 and (
                            self.demo is not None or self.cmd[0] not in (Mode.OFF, Mode.ESTOP)
                        ):
                            self.demo = None
                            self.cmd = OFF
                            self.event('操控心跳超时 · 解除使能')
                        cmd = self.demo_command() if self.demo is not None else self.cmd
                        if self.cmd[0] in (Mode.CLEAR, Mode.ESTOP):
                            self.cmd = OFF
                        alarm = self.test[0] if self.test and self.test[1] > begin else None
                        if not alarm:
                            self.test = None
                    if alarm == 'link':
                        self.closed.wait(0.02)
                        continue
                    if plant:
                        plant.alarms = {alarm} if alarm else set()
                    start = monotonic()
                    try:
                        t = link.request(*cmd, raw=plant.raw() if plant else None)
                    except TimeoutError:
                        with self.lock:
                            self.cmd = OFF
                            self.demo = None
                            self.event('串口无响应，停止控制')
                            self.error = '等待串口恢复'
                        continue
                    elapsed = round(1000 * (monotonic() - start), 2)
                    raw = {key: t[key] for key in FIELDS}
                    invalid = []
                    for key in ['temp_centi', 'rh_centi', 'ppm']:
                        try:
                            t[key] = corrected(key, t[key], self.coeff)
                        except ValueError:
                            t[key] = None
                            invalid.append(key)
                    t['outside_calibration'] = invalid
                    if t['ms'] // 200 != self.state.get('ms', -200) // 200:
                        self.vision(plant)
                    with self.lock:
                        old = self.state
                        self.error = None
                        self.state = dict(
                            t,
                            source=self.source,
                            latency=elapsed,
                            thermal=self.heat,
                            frame=self.frame_no,
                            visible=bool(self.visible),
                            rms_dbfs=self.sound_dbfs,
                            **(plant.state() if plant else {}),
                        )
                        if t['faults']:
                            self.demo = None
                            # A reset or E-stop may have arrived after the previous
                            # transaction left the lock. Never lose it to stale state.
                            if self.cmd[0] not in (Mode.ESTOP, Mode.CLEAR):
                                self.cmd = OFF
                        if old.get('mode') != t['mode'] or old.get('faults') != t['faults']:
                            self.event(
                                MODE_NAMES[t['mode']]
                                + (' · ' + ' / '.join(t['causes']) if t['causes'] else '')
                            )
                        x, y = t['x_mm'], t['y_mm']
                        if math.dist(self.route[-1], (x, y)) > 12:
                            self.route.append([x, y])
                            if len(self.route) > 3000:
                                self.route = self.route[::2] + [self.route[-1]]
                        self.log.append(
                            dict(raw, source=self.source, requested=int(cmd[0]), command_mm_s=cmd[1])
                        )
                        if not self.trace or t['ms'] - self.trace[-1][0] >= 100:
                            self.trace.append([t['ms'], t['speed'], t['pull_cn'], t['bus_mv']])
                    if plant:
                        plant.advance(t)
                    self.closed.wait(max(0, 0.020 - (monotonic() - begin)))
        except Exception as err:  # noqa: BLE001 - terminate the controller worker and publish its failure
            import traceback

            traceback.print_exc()
            with self.lock:
                self.error = str(err)
                self.cmd = OFF
                self.demo = None

    def snapshot(self, who):
        with self.lock:
            return {
                't': self.state,
                'operator': self.operator is who,
                'session': self.session,
                'sim': self.sim,
                'has_lab': self.has_lab,
                'trace': list(self.trace),
                'route': self.route[-3000:],
                'events': list(self.events)[:30],
                'markers': list(self.markers),
                'error': self.error,
                'demo': self.demo,
                'alarm': self.test[0] if self.test else None,
            }

    def archive(self):
        with self.lock:
            rows = list(self.log)
            notes = {
                'session': self.session,
                'source': self.source,
                'events': list(self.events),
                'markers': self.markers.copy(),
                'coordinates': 'B02 local x forward / y left, metres. Yaw gyro + wheel odometry.',
                'calibration': self.coeff,
                'telemetry': 'before optional host calibration, last 90000 samples',
            }
            frames = self.snapshots.copy()
        buf = StringIO()
        if rows:
            writer = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator='\n')
            writer.writeheader()
            writer.writerows(rows)
        result = BytesIO()
        with ZipFile(result, 'w', ZIP_DEFLATED) as z:
            z.writestr('telemetry.csv', buf.getvalue().encode('utf-8-sig'))
            z.writestr('mission.json', json.dumps(notes, indent=2, ensure_ascii=False))
            for path, frame in frames.items():
                z.writestr(path, frame)
        return result.getvalue()


def create_app(options):
    m = Mission(options)
    root = web.Application()

    async def life(app):
        m.worker.start()
        if options.open:
            import webbrowser

            asyncio.get_running_loop().call_later(0.5, webbrowser.open, f'http://127.0.0.1:{options.port}/')
        yield
        m.closed.set()
        await asyncio.to_thread(m.worker.join, 2.0)

    root.cleanup_ctx.append(life)

    async def ws(request):
        if request.headers.get('Origin') != 'http://' + request.host or request.host.split(':')[0] not in (
            '127.0.0.1',
            'localhost',
        ):
            raise web.HTTPForbidden()
        socket = web.WebSocketResponse(heartbeat=12, max_msg_size=4096)
        await socket.prepare(request)
        with m.lock:
            m.observers += 1
            if m.operator is None:
                m.operator = socket

        async def push():
            while not socket.closed:
                with m.lock:
                    if m.operator is None:
                        m.operator = socket
                await socket.send_json(m.snapshot(socket))
                await asyncio.sleep(0.1)

        task = asyncio.create_task(push())
        try:
            async for item in socket:
                if item.type != WSMsgType.TEXT:
                    break
                try:
                    message = item.json()
                    if not isinstance(message, dict):
                        raise TypeError('指令格式错误')
                    m.handle(socket, message)
                except (ValueError, TypeError, KeyError, OverflowError) as err:
                    await socket.send_json({'notice': str(err)})
        finally:
            task.cancel()
            m.release(socket)
            with m.lock:
                m.observers -= 1
        return socket

    async def image(request):
        rgb = request.query.get('kind') == 'rgb'
        picture = m.visible if rgb else m.last_frame
        if not picture:
            raise web.HTTPNotFound()
        return web.Response(
            body=picture,
            content_type='image/jpeg' if rgb else 'image/png',
            headers={'Cache-Control': 'no-store'},
        )

    async def archive(request):
        result = await asyncio.to_thread(m.archive)
        return web.Response(
            body=result,
            content_type='application/zip',
            headers={'Content-Disposition': f'attachment; filename="{m.session}.zip"'},
        )

    async def home(request):
        return web.FileResponse(ASSETS / 'index.html')

    async def array_lab(request):
        return web.FileResponse(ARRAY_LAB)

    root.router.add_get('/', home)
    if m.has_lab:
        root.router.add_get('/array', array_lab)
    root.router.add_get('/ws', ws)
    root.router.add_get('/image', image)
    root.router.add_get('/export', archive)
    root.router.add_static('/static', ASSETS)
    return root


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--open', action='store_true', help='Open the operator screen')
    parser.add_argument('--serial', help='Explicitly connect the physical bench target at 115200 baud')
    parser.add_argument('--thermal', type=Path, help='External atomic 160x120 0.01 K frame (bench only)')
    parser.add_argument(
        '--head', type=Path, help='Folder with fresh visible.jpg and level.json from head computer'
    )
    parser.add_argument('--calibration', type=Path, help='Operator-side display calibration from sensors.py')
    args = parser.parse_args()
    if (args.thermal or args.head) and not args.serial:
        parser.error('External inputs need a bench serial port')
    web.run_app(create_app(args), host='127.0.0.1', port=args.port)


if __name__ == '__main__':
    main()
