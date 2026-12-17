# SPDX-License-Identifier: MIT
"""S1 binary transport. Only the SIL image accepts externally supplied transducer data."""

import binascii
import subprocess
from enum import IntEnum
from queue import Empty, Queue
from struct import Struct
from threading import Thread
from time import monotonic

from tools import IMAGES, tool

SYNC = b'S1'
HEADER = Struct('<BBHB')
CRC = Struct('<H')
COMMAND = Struct('<BBhh')
TRANSDUCERS = Struct('<5HhBB6s12sB')
STATE = Struct('<IHBB4HhH4h4i2HBB15h')
FIELDS = [
    'ms',
    'faults',
    'mode',
    'flags',
    'bus_mv',
    'current_ma',
    'pull_cn',
    'ppm',
    'temp_centi',
    'rh_centi',
    'demand',
    'speed',
    'pwm',
    'winch',
    'payout_mm',
    'x_mm',
    'y_mm',
    'yaw_mdeg',
    'sigma_mm',
    'dropped',
    'valid',
    'digital',
]
FAULTS = (
    '通信超时',
    '急停',
    '母线电压',
    '过流',
    '漏水',
    '张力过高',
    '驱动器故障',
    '传感器无效',
    '指令越界',
    '放缆限位',
    '卷盘卡滞',
    '轮轴无反馈',
)


class Mode(IntEnum):
    OFF = 0
    ARM = 1
    DRIVE = 2
    SAMPLE = 3
    LISTEN = 4
    RECOVER = 5
    TRIP = 6
    CLEAR = 7
    ESTOP = 8


def pack(kind, seq, payload):
    frame = HEADER.pack(1, kind, seq, len(payload)) + payload
    return SYNC + frame + CRC.pack(binascii.crc_hqx(frame, 0xFFFF))


def decode(payload):
    a = STATE.unpack(payload)
    t = dict(zip(FIELDS, a[:-15], strict=True))
    t['joints'] = list(a[-15:])
    t['causes'] = [name for i, name in enumerate(FAULTS) if t['faults'] & (1 << i)]
    if not t['valid'] & 8:
        t['temp_centi'] = t['rh_centi'] = None
    if not t['valid'] & 16:
        t['ppm'] = None
    return t


class Controller:
    """One command in flight. A reader isolates frame parsing from the operator loop."""

    sil_id = 0x10
    sil_image = IMAGES / 'S1_B2_sil.elf'

    def __init__(self, port=None, *, sil_devices=()):
        self.seq = 0
        self.frames = Queue(maxsize=128)
        self.lapses = []
        self.port = port
        self.proc = None
        self.closed = False
        if port:
            if sil_devices:
                raise ValueError('Virtual devices require the SIL target')
            import serial

            self.kind = 0x11
            self.rx = self.tx = serial.Serial(port, 115200, timeout=0.05, write_timeout=0.1)
        else:
            self.kind = self.sil_id
            args = [
                tool('qemu-system-arm'),
                '-M',
                'netduinoplus2',
                '-display',
                'none',
                '-monitor',
                'none',
                '-serial',
                'stdio',
                '-no-reboot',
                '-kernel',
                str(self.sil_image),
                *sil_devices,
            ]
            self.proc = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0)
            self.rx, self.tx = self.proc.stdout, self.proc.stdin
        self.thread = Thread(target=self._reader, daemon=True)
        self.thread.start()
        if not port:
            try:
                kind, seq, msg = self.receive(5.0)
                if (kind, seq, msg) != (0x80, 0, b'B2' + bytes([self.kind, 1, 20])):
                    raise RuntimeError('Unexpected B2/QEMU greeting')
            except BaseException:
                self.close()
                raise

    def _reader(self):
        pending = bytearray()
        try:
            while not self.closed:
                part = self.rx.read(max(1, self.rx.in_waiting) if self.port else 1024)
                if not part:
                    if self.port:
                        continue
                    break
                pending.extend(part)
                while len(pending) >= 9:
                    start = pending.find(SYNC)
                    if start < 0:
                        del pending[:-1]
                        break
                    del pending[:start]
                    if len(pending) < 9:
                        break
                    version, kind, seq, n = HEADER.unpack_from(pending, 2)
                    if version != 1 or n > 96:
                        del pending[0]
                        continue
                    if len(pending) < 9 + n:
                        break
                    if binascii.crc_hqx(pending[2 : n + 7], 0xFFFF) != CRC.unpack_from(pending, n + 7)[0]:
                        del pending[0]
                        continue
                    self.frames.put((kind, seq, bytes(pending[7 : n + 7])), timeout=0.2)
                    del pending[: 9 + n]
        except (OSError, ValueError) as err:
            if not self.closed:
                self.frames.put(err, timeout=0.2)
        finally:
            if not self.closed:
                self.frames.put(EOFError('MCU disconnected'), timeout=0.2)

    def receive(self, timeout=0.5):
        try:
            frame = self.frames.get(timeout=max(0, timeout))
        except Empty as error:
            raise TimeoutError('B2: no telemetry frame') from error
        if isinstance(frame, Exception):
            raise frame
        return frame

    def request(self, mode=Mode.OFF, speed=0, steer=0, gait=0, raw=None):
        if self.port and raw is not None:
            raise ValueError('Bench image requires physical readings')
        if not self.port and (raw is None or len(raw) != TRANSDUCERS.size):
            raise ValueError('SIL requires one raw sensor packet')
        cmd = COMMAND.pack(mode, gait, speed, steer)
        return self._exchange(cmd + (raw or b''))

    def _exchange(self, payload):
        self.seq = (self.seq + 1) & 65535
        self.tx.write(pack(self.kind, self.seq, payload))
        end = monotonic() + 0.55
        while True:
            kind, seq, msg = self.receive(end - monotonic())
            if kind == 0xE0:
                self.lapses.append(int.from_bytes(msg, 'little'))
            if seq == self.seq and kind == self.kind | 0x80:
                return self.decode_status(msg)

    decode_status = staticmethod(decode)

    def close(self):
        if self.closed:
            return
        self.closed = True
        if self.proc:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=1)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
        else:
            try:
                self.tx.write(pack(self.kind, (self.seq + 1) & 65535, COMMAND.pack(Mode.OFF, 0, 0, 0)))
            except OSError:
                pass
        self.rx.close()
        if self.rx is not self.tx:
            self.tx.close()
        self.thread.join(timeout=0.3)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


def sht_crc(pair):
    crc = 0xFF
    for val in pair:
        crc ^= val
        for _ in range(8):
            crc = ((crc << 1) ^ (0x31 if crc & 128 else 0)) & 255
    return crc


def sht_word(value):
    word = round(max(0, min(1, value)) * 65535).to_bytes(2, 'big')
    return word + bytes([sht_crc(word)])


def adc(mv):
    return max(0, min(4095, round(mv * 4095 / 3300)))


def sample(
    bus=24.0,
    current=0.32,
    pull=0.65,
    wheel=0,
    reel=0,
    gyro_dps=0.0,
    digital=0,
    valid=31,
    temp=24.0,
    humidity=62.0,
    ppm=455,
    gas=None,
    scale=1,
    bad_crc=False,
):
    """Transducer transfer functions for SIL only. Voltage V, current A, force N."""
    th = bytearray(sht_word((temp + 45) / 175) + sht_word((humidity + 6) / 125))
    if bad_crc:
        th[-1] ^= 1
    if gas is None:
        gas = f' Z {round(ppm / scale):05d}\r\n'.encode('ascii')
    return TRANSDUCERS.pack(
        adc(bus * 1000 / 11),
        adc(current * 1000),
        adc(200 + pull * 100),
        round(wheel) & 65535,
        round(reel) & 65535,
        max(-32768, min(32767, round(gyro_dps / 0.00875))),
        digital,
        valid,
        th,
        gas,
        scale,
    )
