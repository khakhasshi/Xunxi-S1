# SPDX-License-Identifier: MIT
"""Local, editable 3D S1 search missions. Run from the B2 Python environment."""

import argparse
import asyncio
import gzip
import json
import math
import struct
from functools import lru_cache
from pathlib import Path

import mujoco as mj
import numpy as np
from aiohttp import web
from docking import ModuleChannels, enumerate_nodes, fixture, start_node
from estimate import estimate, reduce_window
from mission_relay import Relay
from model_pilot import MODEL, Pilot, driving_models
from navigation import ANGLES, load, ranges
from play_route import FieldRoute
from rig import PERIOD, Rig, Scanner
from vector_pilot import VectorController, VectorPilot
from wire import Mode, sample
from world import Instruments

UI = Path(__file__).parent / 'play_ui'
BOUNDS = (-2.0, 6.0, -1.8, 1.8)
# Half extents in x, y and full height. Rotations are multiples of 90 degrees.
CATALOG = {
    'crate': (0.22, 0.22, 0.43),
    'wall': (0.13, 0.69, 0.42),
    'pipe': (0.11, 0.50, 0.22),
    'rubble': (0.36, 0.29, 0.24),
}
LABELS = {'crate': '物资箱', 'wall': '断墙', 'pipe': '落管', 'rubble': '碎石堆'}
OFF = (Mode.OFF, 0, 0, 0)
ARM = (Mode.ARM, 0, 0, 0)


def validated(data):
    if not isinstance(data, dict) or set(data) - {'driver', 'signal', 'motion', 'model'} != {
        'target',
        'objects',
        'slot',
        'method',
    }:
        raise ValueError('场景数据不完整')
    if data.get('motion', 'straight') not in ('straight', 'wave'):
        raise ValueError('步态无效')
    if 'model' in data and (not isinstance(data['model'],str) or data.get('driver','classic')=='classic'):
        raise ValueError('驾驶模型只能用于大模型驾驶')
    if data.get('driver', 'classic') not in ('classic', 'model', 'model-vector', 'haiku55', 'haiku55-vector') or data.get(
        'signal', 'normal'
    ) not in (
        'normal',
        'decoy',
        'absent',
    ):
        raise ValueError('驾驶方式或信号类型无效')
    if type(data['slot']) is not int or data['slot'] not in (3, 5) or data['method'] not in ('Ew', 'E'):
        raise ValueError('不支持的机器人配置')

    def point(v):
        if (
            not isinstance(v, list)
            or len(v) != 2
            or not all(type(q) in (float, int) and math.isfinite(q) for q in v)
        ):
            raise ValueError('坐标无效')
        return v

    tx, ty = point(data['target'])
    if not 0.65 <= tx <= 5.6 or abs(ty) > 1.45:
        raise ValueError('目标需在前方搜索区 X=0.65–5.60 m，|Y|≤1.45 m')
    if not isinstance(data['objects'], list) or len(data['objects']) > 36:
        raise ValueError('最多放置 36 个障碍')
    boxes = []
    for o in data['objects']:
        if (
            not isinstance(o, dict)
            or set(o) != {'kind', 'xy', 'rot'}
            or o['kind'] not in CATALOG
            or type(o['rot']) is not int
            or o['rot'] not in range(4)
        ):
            raise ValueError('障碍类型或朝向无效')
        x, y = point(o['xy'])
        hx, hy, _ = CATALOG[o['kind']]
        if o['rot'] % 2:
            hx, hy = hy, hx
        if x - hx < BOUNDS[0] or x + hx > BOUNDS[1] or y - hy < BOUNDS[2] or y + hy > BOUNDS[3]:
            raise ValueError('障碍超出场界')
        if x - hx < 0.40 and x + hx > -1.55 and abs(y) < hy + 0.18:
            raise ValueError('请留出蛇身启动区')
        if abs(tx - x) < hx + 0.10 and abs(ty - y) < hy + 0.10:
            raise ValueError('目标与障碍重叠')
        if any(
            abs(x - bx) < hx + bhx - 0.001 and abs(y - by) < hy + bhy - 0.001 for bx, by, bhx, bhy in boxes
        ):
            raise ValueError('两个障碍重叠，请移动后重试')
        boxes.append((x, y, hx, hy))
    return data


def primitives(kind):
    hx, hy, h = CATALOG[kind]
    if kind == 'pipe':
        return [('cylinder', (0, 0, h / 2), (hx, hy), 90, 0)]
    if kind == 'rubble':
        return [
            ('box', (-0.14, -0.06, 0.09), (0.16, 0.13, 0.09), 0, 18),
            ('box', (0.13, 0.09, 0.12), (0.17, 0.12, 0.12), 0, -23),
            ('box', (0.12, -0.17, 0.055), (0.10, 0.075, 0.055), 0, 12),
        ]
    return [('box', (0, 0, h / 2), (hx, hy, h / 2), 0, 0)]


def attitude(tilt, yaw):
    a, b = np.radians([tilt, yaw]) / 2
    return (
        math.cos(b) * math.cos(a),
        math.cos(b) * math.sin(a),
        math.sin(b) * math.sin(a),
        math.sin(b) * math.cos(a),
    )


def geometries(scene, datum):
    geoms = []
    for i, obj in enumerate(scene['objects']):
        yaw = obj['rot'] * 90
        c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
        for j, (shape, (dx, dy, z), size, tilt, ang) in enumerate(primitives(obj['kind'])):
            x, y = obj['xy']
            geoms.append(
                {
                    'name': f'object_{i}_{j}',
                    'type': shape,
                    'pos': (x + c * dx - s * dy + datum[0], y + s * dx + c * dy + datum[1], z),
                    'size': size,
                    'quat': attitude(tilt, yaw + ang),
                }
            )
    return geoms


def pose(r):
    pos = r.d.xpos[1:].copy()
    pos[:, :2] -= r.origin
    return np.column_stack((pos, r.d.xquat[1:])).round(5).tolist()


@lru_cache(maxsize=1)
def robot_asset():
    """One copy of each CAD mesh, referenced by body-local transforms (Z up)."""
    m = load(visuals=True)
    rest = Rig()
    assert [m.body(i).name for i in range(m.nbody)] == [rest.m.body(i).name for i in range(rest.m.nbody)]
    payload = bytearray()
    meshes = []
    for i in range(m.nmesh):
        verts = m.mesh_vert[m.mesh_vertadr[i] : m.mesh_vertadr[i] + m.mesh_vertnum[i]]
        faces = m.mesh_face[m.mesh_faceadr[i] : m.mesh_faceadr[i] + m.mesh_facenum[i]]
        meshes.append([len(payload), len(verts), len(faces)])
        payload.extend(verts.astype('<f4').tobytes())
        payload.extend(faces.astype('<u4').tobytes())
    parts = []
    for i in np.where(m.geom_group == 2)[0]:
        parts.append(
            [
                int(m.geom_bodyid[i]) - 1,
                int(m.geom_dataid[i]),
                m.geom_pos[i].tolist(),
                m.geom_quat[i].tolist(),
                m.mat_rgba[m.geom_matid[i], :3].tolist(),
            ]
        )
    meta = json.dumps(
        {
            'meshes': meshes,
            'parts': parts,
            'rest': pose(rest),
            'bodies': [m.body(i).name for i in range(1, m.nbody)],
        },
        separators=(',', ':'),
    ).encode()
    meta += b' ' * ((-len(meta)) % 4)
    return gzip.compress(struct.pack('<I', len(meta)) + meta + payload, compresslevel=5)


class Beacon:
    """Synthetic plume and line-of-sight instruments; only this environment knows the target."""

    mask = np.array([0, 0, 0, 0, 0, 1], np.uint8)

    def __init__(self, xy, signal='normal'):
        self.xy = np.asarray(xy)
        self.signal = signal

    def sample(self, r):
        p = r.ports()
        if self.signal == 'absent':
            return np.zeros(len(p)), None, False
        delta = p[:, :2] - self.xy
        sigma = 0.23 + 0.17 * np.maximum(0, -delta[:, 0])
        gas = 990 * np.exp(-abs(delta[:, 0]) / 3.4 - 0.5 * (delta[:, 1] / sigma) ** 2)
        gas *= np.exp(-2 * np.maximum(delta[:, 0], 0))
        origin = r.d.site('nose').xpos
        vector = np.r_[self.xy + r.origin, 0.12] - origin
        distance = np.linalg.norm(vector)
        idx = np.array([-1], np.int32)
        hit = mj.mj_ray(r.m, r.d, origin, vector / max(distance, 1e-6), self.mask, True, -1, idx)
        visible = hit < 0 or hit >= distance
        near = bool(distance <= 0.30 and visible)
        if self.signal == 'decoy':
            vector = np.r_[self.xy * [1, -1] + r.origin, 0.12] - origin
            distance = np.linalg.norm(vector)
            hit = mj.mj_ray(r.m, r.d, origin, vector / max(distance, 1e-6), self.mask, True, -1, idx)
            visible = hit < 0 or hit >= distance
        forward = -r.d.xmat[r.eye, [0, 3]]
        bearing = math.atan2(vector[1], vector[0]) - math.atan2(forward[1], forward[0])
        bearing = math.atan2(math.sin(bearing), math.cos(bearing))
        thermal = bearing if visible and distance < 3.8 and abs(bearing) < math.radians(37) else None
        return gas, thermal, near


class Game:
    def __init__(self, data, stack):
        self.cfg = validated(data)
        self.vector = self.cfg.get('driver') in ('model-vector','haiku55-vector')
        self.head = stack.enter_context(VectorController() if self.vector else Scanner())
        discovered = enumerate_nodes(
            [stack.enter_context(start_node(slot, uid)) for slot, uid in fixture(data['slot'])]
        )
        self.nodes = [self.head, *[node for _, _, node in discovered]]
        self.channels = ModuleChannels([c for _, c, _ in discovered])
        datum = Rig().origin
        self.r = Rig(
            load(obstacles=(), fixtures=geometries(data, datum)),
            pod_layout=True,
            stations=[s for s, _, _ in discovered],
        )
        self.beacon = Beacon(data['target'], data.get('signal', 'normal'))
        self.pilot = (VectorPilot(data.get('model')) if self.vector else
                      Pilot(data.get('model')) if data.get('driver','classic') != 'classic' else None)
        if self.pilot:
            stack.callback(self.pilot.scratch.cleanup)
        self.instrument = Instruments(42, 6001)
        self.planner = FieldRoute()
        self.board = None
        self.cmd = OFF
        self.wave_allowed = False
        self.gait_hits = set()
        self.k = 0
        self.enabled = np.zeros(4, bool)
        self.scan_rows = []
        self.holds = []
        self.scan_start = None
        self.scanned = False
        self.wind = []
        self.ray = None
        self.confirm = 0
        self.hit = None
        self.phase = 'boot'
        self.outcome = None
        self.detail = ''
        self.ports_ppm = [None] * 4
        self.events = []
        self.mask = self.r.m.geom_group == 5

    def event(self, phase, text):
        if self.phase != phase or not self.events:
            self.phase = phase
            self.events.append([round(self.k * PERIOD, 2), text])

    def finish(self, outcome, reason):
        self.outcome = outcome
        self.detail = reason
        self.event(outcome, reason)
        if self.pilot and self.pilot.log and 'result' not in self.pilot.log[-1]:
            self.pilot.log[-1].update(result=outcome, end_s=round(self.k * PERIOD, 2))

    def rear_range(self):
        tail = self.r.d.site('fin').xpos
        theta = math.atan2(self.r.d.xmat[self.r.tail, 3], self.r.d.xmat[self.r.tail, 0])
        hits = [
            mj.mj_ray(
                self.r.m,
                self.r.d,
                tail,
                np.array([math.cos(theta + d), math.sin(theta + d), 0.0]),
                Beacon.mask,
                True,
                -1,
                np.array([-1], np.int32),
            )
            for d in (-0.45, 0.0, 0.45)
        ]
        return min((round(v, 3) for v in hits if 0 <= v <= 3.2), default=None)

    def inspect(self, d):
        if self.hit is None and d.ncon:
            pairs = d.contact.geom
            matches = np.flatnonzero(self.mask[pairs].any(axis=1))
            if len(matches):
                pair = pairs[matches[0]]
                barrier = next(int(g) for g in pair if self.mask[g])
                body = next(int(g) for g in pair if not self.mask[g])
                idx = int(self.r.m.geom(barrier).name.split('_')[1])
                self.hit = f'{self.r.m.body(self.r.m.geom_bodyid[body]).name} 触碰{LABELS[self.cfg["objects"][idx]["kind"]]} #{idx + 1}'

    def tick(self):
        r = self.r
        k = self.k
        gas, thermal, near = self.beacon.sample(r)
        if self.hit:
            self.finish('collision', self.hit)
            return
        if k >= 5500:
            self.finish('timeout', '110 秒任务预算耗尽，未确认目标')
            return
        xy = np.zeros(2) if self.board is None else np.array([self.board['x_mm'], self.board['y_mm']]) * 0.001
        yaw = 0 if self.board is None else math.radians(self.board['yaw_mdeg'] * 0.001)
        j01 = math.radians(round(math.degrees(r.d.qpos[r.q[0]]), 1))
        if self.vector:
            self.pilot.near = near
        elif self.pilot:
            self.pilot.observe(self, thermal if self.cfg['method'] == 'E' else None, near, yaw, j01)
        if k < 15:
            self.event('boot', '启动四个 MCU，读取载荷身份')
            self.cmd = OFF
        elif k < 30:
            self.event('armed', '传感节点就绪，轮驱使能')
            self.cmd = ARM
        elif self.pilot:
            nose = r.d.site('nose').xpos[:2] - r.origin
            tail = r.d.site('fin').xpos[:2] - r.origin
            if nose[0] > 5.87 or tail[0] < -1.91 or max(abs(nose[1]), abs(tail[1])) > 1.74:
                self.finish('boundary', '越出试验区保护边界')
                return
            self.cmd = self.pilot.command(self)
        elif near:
            self.event('confirm', '收到近距信标，停车连续确认')
            self.cmd = (Mode.SAMPLE, 0, 0, 0)
        elif self.phase == 'confirm':
            self.finish('lost', '停车后近距信标丢失，复核未通过')
            return
        elif not self.scanned:
            if self.scan_start is None:
                self.scan_start = k
            i = k - self.scan_start
            # Four settled 1.2 s windows and the same A-B-A fit as the DSA desk.
            ends = (260, 585, 960, 1335)
            if i in ends:
                t = np.array([row[0] for row in self.scan_rows])
                self.holds.append(
                    reduce_window(
                        t,
                        np.array([v[1] for v in self.scan_rows]),
                        np.array([v[2] for v in self.scan_rows]),
                        np.array([v[3] for v in self.scan_rows]),
                        np.array([v[4] for v in self.scan_rows]),
                        k * PERIOD,
                    )
                )
                if i == ends[-1]:
                    ans = estimate(
                        self.cfg['method'],
                        self.holds[0],
                        self.holds[1:],
                        np.array(self.wind),
                        self.ray,
                        plane_x=3.0,
                    )
                    self.planner.preference = ans['hint_y_m'] or 0.0
                    self.event(
                        'survey',
                        f'镜像测量：{ {0: "无可靠侧向，继续搜索", 1: "左侧复核", -1: "右侧复核"}[ans["side"]] }',
                    )
                    self.scanned = True
            gait = 0 if i < 260 or i >= 1335 else 3 if 585 <= i < 960 else 2
            if not self.scanned:
                self.event(
                    f'scan{gait}', {0: '停驻采气 · 直列', 2: '镜像扫描 · 左摆', 3: '镜像扫描 · 右摆'}[gait]
                )
            self.cmd = (Mode.SAMPLE, 0, 0, gait)
            if i in [v - 30 for v in ends]:
                self.wind.append(np.tile([-0.08, 0.0], (4, 1)) + self.instrument.wind_error[len(self.wind)])
                if i == ends[0] - 30 and thermal is not None:
                    self.ray = yaw - j01 + thermal
        elif k % 5 == 0:
            nose = r.d.site('nose').xpos[:2] - r.origin
            if nose[0] > 5.87 or abs(nose[1]) > 1.74:
                self.finish('boundary', '到达试验场边界，仍未确认目标')
                return
            scan = ranges(r)
            if self.cfg['method'] == 'E' and thermal is not None:
                self.planner.preference = np.clip(xy[1] + 1.2 * math.tan(thermal + yaw - j01), -1.60, 1.60)
            tail = r.d.site('fin').xpos
            tail_xy = tail[:2] - r.origin
            rear_clear = tail_xy[0] > -1.91 and abs(tail_xy[1]) < 1.69
            if self.planner.phase == 'reverse':
                theta = math.atan2(r.d.xmat[r.tail, 3], r.d.xmat[r.tail, 0])
                for delta in (-0.45, 0.0, 0.45):
                    v = np.array([math.cos(theta + delta), math.sin(theta + delta), 0.0])
                    dist = mj.mj_ray(r.m, r.d, tail, v, Beacon.mask, True, -1, np.array([-1], np.int32))
                    rear_clear &= not 0 <= dist < 0.22
            cmd = self.planner.command(xy, yaw, j01, scan, rear_clear)
            if cmd is None:
                self.finish('blocked', self.planner.reason)
                return
            self.cmd = cmd
            self.event(
                self.planner.phase,
                {
                    'drive': '搜索前进 · 多段绕行',
                    'prepare': '为绕过墙端预转向',
                    'reverse': '后方净距复核 · 倒车调整入弯角度',
                }[self.planner.phase],
            )
        if (
            not self.vector
            and self.cfg.get('motion') == 'wave'
            and self.cmd[0] == Mode.DRIVE
            and self.cmd[1] > 0
        ):
            if k % 5 == 0:
                self.update_wave_clearance(xy, yaw, j01)
            use_wave = self.wave_allowed and self.phase not in ('prepare', 'reverse')
            self.cmd = (*self.cmd[:3], int(use_wave))
        else:
            # Check clearance again before growing a new wave after any stop.
            self.wave_allowed = False
        raw = self.channels.encode(self.instrument.read(k, gas, self.enabled), self.instrument)
        r.co2 = int(raw[0])
        board = self.head.request(
            *self.cmd, raw=r.raw(), **({'targets': self.pilot.targets} if self.vector else {})
        )
        mode = self.cmd[0] if self.cmd[0] in (Mode.OFF, Mode.SAMPLE) else Mode.ARM
        pods = []
        for site, node, val in zip(r.names[1:], self.nodes[1:], raw[1:], strict=True):
            pod_mode = mode
            if self.vector and self.cmd[0] != Mode.OFF:
                sampling_ok = (
                    self.pilot.current is not None
                    and k >= self.pilot.first
                    and board['flags'] & 64
                    and abs(board['speed']) < 10
                )
                pod_mode = Mode.SAMPLE if sampling_ok and site in self.pilot.sensors['gas'] else Mode.ARM
            pods.append(node.request(pod_mode, raw=sample(ppm=int(val))))
        packets = [board, *pods]
        self.board = board
        self.enabled = np.array([bool(v['flags'] & 4) for v in packets])
        valid = self.enabled & self.instrument.ok[k] & np.array([bool(v['valid'] & 16) for v in packets])
        ppm = self.channels.calibrate(np.array([v['ppm'] or 0 for v in packets]), self.instrument)
        self.ports_ppm = [round(v) if ok else None for v, ok in zip(ppm, valid, strict=True)]
        if self.vector:
            observing = self.pilot.current is not None and k >= self.pilot.first
            self.pilot.observe(
                self, thermal if observing and self.pilot.sensors['thermal'] else None, near, yaw, j01
            )
            self.pilot.snapshot(self, board, self.enabled)
        if any(v['faults'] or v['dropped'] for v in packets):
            self.finish('fault', '控制器保护：' + str([v['causes'] for v in packets if v['faults']]))
            return
        if not self.pilot and not self.scanned and self.scan_start is not None:
            snap = r.record(board, k * PERIOD, self.cmd)
            self.scan_rows.append((k * PERIOD, snap['xy'], ppm, valid, snap['pump']))
            if len(self.scan_rows) > 64:
                self.scan_rows.pop(0)
        self.confirm = (
            self.confirm + 1
            if near and valid[0] and ppm[0] > 560
            else (self.confirm if near and not valid[0] else 0)
        )
        r.advance(board, inspect_step=self.inspect)
        self.k += 1
        if self.hit:
            self.finish('collision', self.hit)
        elif self.confirm >= 35:
            self.finish('found', '已找到目标：视线无遮挡、距离 ≤ 0.30 m，停车采气复核通过')

    def frame(self):
        acknowledged = (
            None
            if not self.board
            else {
                'mode': self.board['mode'],
                'wheel_pwm': self.board['pwm'],
                'pump_on': bool(self.board['flags'] & 4),
                'j01_target_deg': self.board['joints'][0] / 1000,
                'wheel_speed_mm_s': self.board['speed'],
            }
        )
        if acknowledged is not None and self.vector:
            acknowledged.update(
                joints_deg=[round(q / 1000, 2) for q in self.board['joints']],
                wheel_pwm=list(self.board['wheel_pwm']),
                winch_mm_s=self.board['winch'],
                pumps=dict(zip(self.r.names, map(bool, self.enabled), strict=True)),
            )
        return {
            't': round(self.k * PERIOD, 2),
            'phase': self.phase,
            'status': self.outcome,
            'detail': self.detail,
            'bodies': pose(self.r),
            'ports': self.r.ports().round(4).tolist(),
            'ppm': self.ports_ppm,
            'sites': self.r.names,
            'speed': self.board['speed'] if self.board else 0,
            'pull': self.board['pull_cn'] / 100 if self.board else 0,
            'paid': self.board['payout_mm'] / 1000 if self.board else 0,
            'events': self.events[:],
            'plan': self.planner.plan if self.phase == 'drive' else [],
            'gait': '逐轴直控'
            if self.vector
            else '蛇行'
            if self.cmd[0] == Mode.DRIVE and self.cmd[3] == 1
            else '直列'
            if self.cmd[0] == Mode.DRIVE
            else '驻停',
            'yaw_peak_deg': round(
                float(np.max(np.abs(np.degrees(self.r.d.qpos[self.r.q[:15]])[np.arange(15) % 3 != 1]))), 1
            ),
            **(
                {
                    'pilot': {
                        'model': self.pilot.model,
                        'count': len(self.pilot.log),
                        'last': self.pilot.log[-1] if self.pilot.log else None,
                        'command': [int(i) for i in self.cmd],
                        'ack': acknowledged,
                    }
                }
                if self.pilot
                else {}
            ),
        }

    def update_wave_clearance(self, xy, yaw, j01):
        """Use observed range endpoints, including ones now alongside trailing links."""
        scan = ranges(self.r)
        head_yaw = yaw - j01
        forward = np.array([math.cos(yaw), math.sin(yaw)])
        left = np.array([-forward[1], forward[0]])
        nose = xy + 0.156 * forward + 0.164 * np.array([math.cos(head_yaw), math.sin(head_yaw)])
        visible = np.isfinite(scan)
        a = ANGLES[visible] + head_yaw
        points = nose + scan[visible, None] * np.column_stack((np.cos(a), np.sin(a)))
        self.gait_hits.update(map(tuple, np.rint(points / 0.05).astype(int)))
        margin = 0.45 if self.wave_allowed else 0.60
        ahead = 1.45 if self.wave_allowed else 1.70
        delta = np.asarray(list(self.gait_hits)).reshape(-1, 2) * 0.05 - xy
        along = delta @ forward
        crowded = np.any((along >= -1.75) & (along <= ahead) & (abs(delta @ left) <= margin))
        ends = np.stack([xy - 1.5 * forward, xy + 0.32 * forward])
        self.wave_allowed = not crowded and np.max(abs(ends[:, 1])) + margin < BOUNDS[3]

    def step(self):
        for _ in range(5):
            if self.outcome:
                break
            self.tick()
        return self.frame()

    def off(self):
        states = [
            n.request(Mode.OFF, raw=self.r.raw() if j == 0 else sample()) for j, n in enumerate(self.nodes)
        ]
        if self.pilot:
            self.board = states[0]
            self.cmd = OFF
            self.enabled[:] = False
            self.ports_ppm = [None] * 4
        return all(
            not (v['flags'] or v['pwm'] or v['winch'] or any(v['joints']) or any(v.get('wheel_pwm', [])))
            for v in states
        )

    def rearm(self):
        self.board=self.head.request(Mode.ARM,raw=self.r.raw())
        states=[self.board,*[n.request(Mode.ARM,raw=sample()) for n in self.nodes[1:]]]
        if any(s['mode']!=Mode.ARM or s['faults'] for s in states):
            raise RuntimeError('中继自检未通过')
        self.enabled[:]=False


def needs_decision(g):
    return bool(g.pilot and g.k >= 30 and g.pilot.current is None and g.board['mode'] == Mode.OFF)


async def request_decision(g, stopped):
    # No outstanding DRIVE lease when inference starts. Do not run a model call
    # on a live MCU link unless every node acknowledged OFF.
    if not await asyncio.to_thread(g.off):
        g.finish('fault', '等待推理前解除输出失败')
        return
    task = asyncio.create_task(g.pilot.decide(g))
    cancel = asyncio.create_task(stopped.wait())
    try:
        done, _ = await asyncio.wait([task, cancel], return_when=asyncio.FIRST_COMPLETED, timeout=80)
        if cancel in done:
            g.finish('stopped', '操作员中止模型调用')
        elif task not in done:
            g.finish('model_error', '模型调用超时，输出关闭')
        else:
            await task
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, TimeoutError) as exc:
        g.finish('model_error', '模型未返回有效动作：' + str(exc)[:180])
    finally:
        task.cancel()
        cancel.cancel()
        await asyncio.gather(task, cancel, return_exceptions=True)


def create_app():
    app = web.Application()
    relay = Relay(Game, validated, needs_decision, request_decision)
    app.on_shutdown.append(relay.shutdown)

    async def home(req):
        return web.FileResponse(UI / 'index.html')

    async def asset(req):
        return web.Response(
            body=await asyncio.to_thread(robot_asset),
            content_type='application/octet-stream',
            headers={'Content-Encoding': 'gzip', 'Cache-Control': 'private, max-age=3600'},
        )

    async def catalog(req):
        return web.json_response(
            {k: {'size': v, 'parts': primitives(k), 'label': LABELS[k]} for k, v in CATALOG.items()}
        )

    app.router.add_get('/', home)
    app.router.add_get('/robot', asset)
    async def models(req):
        try:
            entries=await asyncio.to_thread(driving_models)
        except RuntimeError as exc:
            return web.json_response({'error':str(exc)},status=503)
        return web.json_response({'default':MODEL['id'],'models':entries})

    app.router.add_get('/models', models)
    app.router.add_get('/catalog', catalog)
    app.router.add_get('/mission', relay.serve)
    app.router.add_static('/ui', UI)
    return app


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--port', type=int, default=8772)
    web.run_app(create_app(), host='127.0.0.1', port=cli.parse_args().port)
