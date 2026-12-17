# SPDX-License-Identifier: MIT
"""Direct articulated control for the simulator, with bounded compound motion leases."""

import math
from pathlib import Path
from struct import Struct

import numpy as np
from model_pilot import Pilot, action, document
from navigation import ANGLES, ranges
from wire import COMMAND, STATE, TRANSDUCERS, Controller, Mode, decode

SET = Struct('<15h4hh')
WHEELS = Struct('<4h')
IDLE = ((0,) * 15, (0,) * 4, 0)
PITCH = (1, 4, 7, 10, 13)


class VectorController(Controller):
    sil_id = 0x14
    sil_image = Path(__file__).resolve().parent / 'firmware/S1_VECTOR_sil.elf'

    def __init__(self):
        super().__init__()  # no physical port

    def request(self, mode=Mode.OFF, speed=0, steer=0, gait=0, raw=None, *, targets=IDLE):
        if raw is None or len(raw) != TRANSDUCERS.size:
            raise ValueError('Vector SIL requires a raw transducer packet')
        joints, wheels, winch = targets
        return self._exchange(
            COMMAND.pack(mode, gait, speed, steer)
            + raw
            + SET.pack(*(round(q / 10) for q in joints), *wheels, winch)
        )

    @staticmethod
    def decode_status(msg):
        t = decode(msg[: STATE.size])
        t['joints'] = [q * 10 for q in t['joints']]  # common host API uses millidegrees
        t['wheel_pwm'] = list(WHEELS.unpack(msg[STATE.size :]))
        return t


def bounded(value, lo, hi):
    if type(value) not in (int, float) or not math.isfinite(value) or not lo <= value <= hi:
        raise ValueError(f'逐轴指令越界（允许 {lo}…{hi}）')


def trajectory(text, sites, thermal_available):
    obj = document(text)
    if obj.get('action') == 'stop':
        return action(text)
    if (
        set(obj) != {'action', 'frames', 'reason'}
        or obj['action'] != 'actuate'
        or not isinstance(obj['reason'], str)
        or not 0 < len(obj['reason']) <= 300
    ):
        raise ValueError('需要 actuate、frames 和简短 reason')
    frames = obj['frames']
    if not isinstance(frames, list) or not 1 <= len(frames) <= 8:
        raise ValueError('每次需要 1–8 个关键帧')
    ticks = 0
    for f in frames:
        if not isinstance(f, dict) or set(f) != {
            'seconds',
            'joints_deg',
            'wheel_pwm',
            'winch_mm_s',
            'sensors',
        }:
            raise ValueError('不完整的逐轴关键帧')
        bounded(f['seconds'], 0.2, 10)
        ticks += round(f['seconds'] / 0.02)
        if not isinstance(f['joints_deg'], list) or len(f['joints_deg']) != 15:
            raise ValueError('必须提供全部 15 个关节角')
        for j, angle in enumerate(f['joints_deg']):
            limit = 28 if j in PITCH else 38
            bounded(angle, -limit, limit)
        if not isinstance(f['wheel_pwm'], list) or len(f['wheel_pwm']) != 4:
            raise ValueError('必须提供 4 根轮轴 PWM')
        for duty in f['wheel_pwm']:
            bounded(duty, -600, 600)
        bounded(f['winch_mm_s'], -160, 300)
        s = f['sensors']
        if not isinstance(s, dict) or set(s) != {'gas', 'wind', 'thermal', 'range'}:
            raise ValueError('必须明确指定感知通道')
        for key, allowed in [('gas', sites), ('wind', sites), ('range', ('front', 'rear'))]:
            selected = s[key]
            if (
                not isinstance(selected, list)
                or any(v not in allowed for v in selected)
                or len(set(selected)) != len(selected)
            ):
                raise ValueError('未安装或重复的感知通道')
        if type(s['thermal']) is not bool or (s['thermal'] and not thermal_available):
            raise ValueError('热像通道不可用')
        if s['gas'] and (any(f['wheel_pwm']) or f['winch_mm_s']):
            raise ValueError('采气关键帧要求轮轴和卷盘停止')
    if ticks > 500 or sum(f['seconds'] for f in frames) > 10.00000001:
        raise ValueError('动作总租期超过 10 秒')
    return {**obj, 'seconds': ticks * 0.02}


class VectorPilot(Pilot):
    retry_empty_reply = True
    instructions = """You directly operate a simulated tethered snake. No planner, map or target coordinates.
Positive field y is left. Locate the tracer, then approach and STOP and sample H00 to confirm the near beacon.
Return one JSON object only. Either {"action":"stop","seconds":0,"reason":"brief Chinese explanation"}
or {"action":"actuate","reason":"brief Chinese explanation","frames":[...]}.
Each frame has EXACT fields seconds (0.2..10), joints_deg (15 numbers, head to tail), wheel_pwm
(4 signed per-mille duties -600..600 ordered B02 B06 B10 B14), winch_mm_s (-160..300, positive payout),
sensors {"gas":[site names],"wind":[site names],"thermal":boolean,"range":["front","rear"]}.
1..8 successive frames, total <=10 seconds. No default angle, wheel or sensor. Do not invent sites.
J02,J05,J08,J11,J14 are pitch +/-28 deg, others yaw +/-38 deg. Negative head yaw pans left.
MCU moves each joint <=25 deg/s; actual angles lag. You may explicitly compose asymmetric shapes and waves.
Use modest pitch on level ground. For forward motion start around +450 PWM per axle and pay out around
+115 mm/s; for reverse use negative wheel duties and reel in. Gas pumping only when all wheels/winch
are commanded zero. Wind/thermal/range can be selected while moving. Only installed sites, thermal only
in E mode. Safety and near beacon remain independent. To scan actively, specify mirrored postures in
successive frames while reading sensors. To confirm, hold still, open the H00 gas channel at least 2 s.
Do not repeat long forward motions on stale bearings; revisit from a different pose. Only simulator scores success.
Example valid stationary inspection (adapt sensors to current configuration): {"action":"actuate","reason":"驻停左探并采样","frames":[{"seconds":3,"joints_deg":[-23,0,-8,-4,0,0,0,0,0,0,0,0,0,0,0],"wheel_pwm":[0,0,0,0],"winch_mm_s":0,"sensors":{"gas":["H00"],"wind":["H00"],"thermal":true,"range":["front","rear"]}}]}
Example valid forward step: {"action":"actuate","reason":"换位复核","frames":[{"seconds":3,"joints_deg":[0,0,0,0,0,0,0,0,0,0,0,0,0,0,0],"wheel_pwm":[430,450,450,430],"winch_mm_s":110,"sensors":{"gas":[],"wind":["H00"],"thermal":true,"range":["front","rear"]}}]}.
When wheels or winch are nonzero, sensors.gas MUST be []. Use separate stationary frames for ppm.
After measuring a plausible persistent direction from the same pose, move to a new viewpoint instead of scanning repeatedly."""

    def __init__(self, model=None):
        super().__init__(model)
        self.targets = IDLE
        self.sensors = {'gas': [], 'wind': [], 'thermal': False, 'range': []}
        self.feedback = {}
        self.frame_readbacks = {}
        self.frame_index = None

    def parse(self, text, g):
        decision = trajectory(text, g.r.names, g.cfg['method'] == 'E')
        self.frame_readbacks = {}
        return decision

    def observation(self, g):
        o = super().observation(g)
        for key in ('forward_gait', 'front_sectors_right_to_left_m', 'rear_clearance_m', 'wind_m_s'):
            del o[key]
        return {
            **o,
            'control': 'direct_vector',
            'last_instrument_frame': self.feedback,
            'previous_keyframe_readbacks': list(self.frame_readbacks.values()),
        }

    def command(self, g):
        self.targets = IDLE
        if self.current is None or g.k < self.first:
            return (Mode.OFF if self.current is None else Mode.ARM), 0, 0, 0
        elapsed = g.k - self.first
        frame = None
        for i, f in enumerate(self.current['frames']):
            duration = round(f['seconds'] / 0.02)
            if elapsed < duration:
                frame = f
                self.frame_index = i
                break
            elapsed -= duration
        reason = None
        if frame is None:
            reason = '逐轴序列到期'
        elif any(frame['wheel_pwm']):
            if g.pilot.near:
                reason = '近距信标，停车等待复核'
            elif g.k % 5 == 0:
                rear = g.rear_range() if min(frame['wheel_pwm']) < 0 else None
                if (max(frame['wheel_pwm']) > 0 and min(ranges(g.r)[abs(ANGLES) < 0.25]) < 0.19) or (
                    rear is not None and rear < 0.19
                ):
                    reason = '近距保护停车'
        if reason:
            self.log[-1].update(result=reason, end_s=round(g.k * 0.02, 2))
            self.current = None
            self.frame_index = None
            g.event('model_wait', reason + '；解除全部轴输出')
            return Mode.OFF, 0, 0, 0
        self.sensors = frame['sensors']
        self.targets = (
            tuple(round(v * 1000) for v in frame['joints_deg']),
            tuple(round(v) for v in frame['wheel_pwm']),
            round(frame['winch_mm_s']),
        )
        mode = (
            Mode.DRIVE
            if any(self.targets[1]) or self.targets[2]
            else Mode.SAMPLE
            if 'H00' in self.sensors['gas']
            else Mode.ARM
        )
        return mode, 0, 0, 0

    def snapshot(self, g, board, enabled):
        # Save the last active sensor/actuator epoch before OFF between model replies.
        if self.current is None or g.k % 5 or g.k < self.first:
            return
        s = self.sensors
        front = None
        if 'front' in s['range']:
            front = [
                round(float(np.min(v)), 2) if np.isfinite(v).any() else None
                for v in np.array_split(ranges(g.r), 5)
            ]
        self.feedback = {
            't_s': round(g.k * 0.02, 2),
            'keyframe': self.frame_index,
            'selected': s,
            'accepted_joints_deg': [v * 0.001 for v in board['joints']],
            'accepted_wheel_pwm': list(board['wheel_pwm']),
            'accepted_winch_mm_s': board['winch'],
            'wheel_encoder_rad_s': g.r.d.qvel[g.r.v[15:]].round(2).tolist(),
            'pump_on': dict(zip(g.r.names, map(bool, enabled), strict=True)),
            'ppm': dict(zip(g.r.names, g.ports_ppm, strict=True)),
            'wind_m_s': {site: [-0.08, 0.0] for site in s['wind']},
            'front_sectors_m': front,
            'rear_clearance_m': g.rear_range() if 'rear' in s['range'] else None,
        }
        self.log[-1]['last_ack'] = self.feedback
        self.frame_readbacks[self.frame_index] = self.feedback
        self.log[-1]['keyframe_readbacks'] = list(self.frame_readbacks.values())
