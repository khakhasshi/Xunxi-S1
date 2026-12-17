# SPDX-License-Identifier: MIT
"""Sensor-only, leased actions for the simulated S1. No serial-port entry point."""

import asyncio
import json
import math
import subprocess
import tempfile
import time
from functools import lru_cache
from pathlib import Path

import numpy as np
from navigation import ANGLES, ranges
from wire import Mode

MODEL = {'providerID': 'amazon-bedrock', 'id': 'us.anthropic.claude-haiku-5-5', 'variant': 'medium'}


@lru_cache(maxsize=1)
def driving_models():
    """Expose only selectable Bedrock chat IDs, not credentials or provider settings."""
    try:
        result = subprocess.run(['opencode','api','get','/api/model'], capture_output=True, text=True,
                                timeout=12, check=True)
        entries = json.loads(result.stdout)['data']
    except (OSError, subprocess.SubprocessError, ValueError, KeyError) as exc:
        raise RuntimeError('无法读取当前 OpenCode 模型目录') from exc
    return {m['id']: {'name':m['name'], 'variant':'medium' if any(
        v['id']=='medium' for v in (m.get('variants') or [])) else None}
        for m in entries if m['providerID']==MODEL['providerID'] and m['type']=='chat'}


def model_ref(selected):
    if selected is None:  # Older callers have no model field.
        return MODEL.copy()
    entry = driving_models().get(selected)
    if entry is None:
        raise ValueError('所选驾驶模型不在当前 Bedrock 对话模型目录中')
    ref = {'providerID':MODEL['providerID'],'id':selected}
    if entry['variant']:
        ref['variant']=entry['variant']
    return ref
INSTRUCTIONS = """You are the direct pilot of a simulated tethered rescue snake. Find and approach an unknown tracer/beacon.
You have no map, goal position or tools. +x initial forward, +y left, positive yaw left. Odometry is approximate.
Driving is not a heading servo: left-positive steer_deg is a per-joint bias; max 3 degrees turns SLOWLY, not on the spot.
look/scan bend the head while braked; do not assume its sight line is body heading. Use measured field bearing, timestamps
and multiple viewpoints. A temporary heat patch can be wrong. Null gas means invalid or pump off. Look to both sides
before giving up. When the near beacon is on, stop moving and sample to confirm. Only the simulator scores a find.
Choose action duration for the available evidence and clearance. Never claim a find yourself.
Return exactly one JSON object with action, seconds, reason (short Chinese operator message), and ONLY the relevant parameters:
look: side left/right/centre (detented head), 1..6s; scan: 4..10s alternating left then right;
sample: 2..8s centred, pump on; drive/reverse: 0.5..10s, speed_mm_s 50..150 (reverse max 110),
steer_deg -3..3; stop: seconds=0. Stop if evidence/options exhausted. Never emit code or prose outside JSON."""


def document(text):
    # Accept a single fenced JSON document; never extract commands from prose.
    lines = text.strip().splitlines()
    if len(lines) >= 3 and lines[0] in ('```json', '```') and lines[-1] == '```':
        text = '\n'.join(lines[1:-1])
    obj = json.loads(text)
    if not isinstance(obj, dict):
        raise TypeError('动作不是 JSON 对象')
    return obj


def action(text):
    obj = document(text)
    name = obj.get('action')
    limits = {
        'look': (1, 6),
        'scan': (4, 10),
        'sample': (2, 8),
        'drive': (0.5, 10),
        'reverse': (0.5, 10),
        'stop': (0, 0),
    }
    if name not in limits:
        raise ValueError('未支持的动作')
    extra = {'look': {'side'}, 'drive': {'speed_mm_s', 'steer_deg'}, 'reverse': {'speed_mm_s', 'steer_deg'}}
    if set(obj) != {'action', 'seconds', 'reason'} | extra.get(name, set()):
        raise ValueError('动作字段不匹配')

    def number(k, lo, hi):
        v = obj[k]
        if type(v) not in (float, int) or not math.isfinite(v) or not lo <= v <= hi:
            raise ValueError(f'{k} 超出限幅')

    number('seconds', *limits[name])
    if not isinstance(obj['reason'], str) or not 0 < len(obj['reason']) <= 300:
        raise ValueError('缺少简短动作说明')
    if name == 'look' and obj['side'] not in ('left', 'right', 'centre'):
        raise ValueError('无效头部姿态')
    if name in ('drive', 'reverse'):
        number('speed_mm_s', 50, 110 if name == 'reverse' else 150)
        number('steer_deg', -3, 3)
    return obj


async def api(path, body, timeout=60):
    p = await asyncio.create_subprocess_exec(
        'opencode',
        'api',
        'post',
        path,
        '--data',
        json.dumps(body, ensure_ascii=False),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        out, _ = await asyncio.wait_for(p.communicate(), timeout)
    finally:
        if p.returncode is None:
            p.kill()
            await p.wait()
    if p.returncode:
        raise RuntimeError(f'OpenCode / Bedrock 调用失败（退出码 {p.returncode}）')
    return json.loads(out)['data']


class Pilot:
    instructions = INSTRUCTIONS
    retry_empty_reply = False

    def parse(self, text, g):
        return action(text)

    def __init__(self, model=None):
        self.model=model_ref(model)
        self.session = None
        self.scratch = tempfile.TemporaryDirectory(prefix='s1-sensor-pilot-')
        self.log = []
        self.spots = []
        self.seeing = False
        self.samples = []
        self.current = None
        self.first = 0
        self.expiry = 0
        self.near = False

    def observe(self, g, thermal, near, yaw, j01):
        self.near = near
        if thermal is None or g.cfg['method'] != 'E':
            self.seeing = False
        else:
            if not self.seeing:
                self.spots.append(
                    {
                        'from_s': round(g.k * 0.02, 2),
                        'at_xy_m': [g.board['x_mm'] / 1000, g.board['y_mm'] / 1000] if g.board else [0, 0],
                    }
                )
                self.spots = self.spots[-8:]
            self.seeing = True
            self.spots[-1].update(
                to_s=round(g.k * 0.02, 2),
                to_xy_m=[g.board['x_mm'] / 1000, g.board['y_mm'] / 1000] if g.board else [0, 0],
                head_yaw_deg=round(math.degrees(yaw - j01), 1),
                bearing_field_deg=round(math.degrees(yaw - j01 + thermal), 1),
            )
        if g.k % 10 == 0 and any(v is not None for v in g.ports_ppm):
            self.samples.append({'t': round(g.k * 0.02, 2), 'ppm': list(g.ports_ppm)})
            self.samples = self.samples[-6:]

    def observation(self, g):
        b = g.board
        scan = ranges(g.r)
        sectors = np.array_split(scan, 5)
        return {
            'sim_s': round(g.k * 0.02, 2),
            'configuration': g.cfg['method'],
            'forward_gait': g.cfg.get('motion', 'straight'),
            'sites': list(g.r.names),
            'odometry_m': [b['x_mm'] / 1000, b['y_mm'] / 1000],
            'yaw_deg': b['yaw_mdeg'] / 1000,
            'joints_deg': np.degrees(g.r.d.qpos[g.r.q[:15]]).round(1).tolist(),
            'front_sectors_right_to_left_m': [
                round(float(min(s)), 2) if np.isfinite(s).any() else None for s in sectors
            ],
            'range_note': 'null = no return within 3.2 m; front FOV +/-55 degrees',
            'rear_clearance_m': g.rear_range(),
            'gas_now_ppm': list(g.ports_ppm),
            'pump_on': bool(b['flags'] & 4),
            'recent_valid_samples': list(self.samples),
            'wind_m_s': [-0.08, 0.0],
            'hotspot_visible_now': self.seeing,
            'bearing_history': [dict(s) for s in self.spots],
            'near_beacon': self.near,
            'tension_n': b['pull_cn'] / 100,
            'paid_m': b['payout_mm'] / 1000,
            'prior_actions': [
                {k: v for k, v in row.items() if k in ('decision', 'result', 'at_s', 'end_s')}
                for row in self.log[-8:]
            ],
        }

    async def decide(self, g):
        observation = self.observation(g)
        started = time.monotonic()
        if self.session is None:
            created = await api(
                '/api/session',
                {
                    'title': f'S1 仿真驾驶 · {self.model["id"]}',
                    'model': self.model,
                    'location': {'directory': str(Path(self.scratch.name).resolve())},
                },
            )
            actual = created.get('model') or {}
            if any(actual.get(k) != self.model.get(k) for k in ('providerID','id','variant')):
                raise RuntimeError('模型或推理档不匹配')
            self.session = created['id']
        prompt = self.instructions + '\nOBSERVATIONS:\n' + json.dumps(observation, ensure_ascii=False)
        for attempt in range(1 + int(self.retry_empty_reply)):
            reply = await api(f'/api/session/{self.session}/generate', {'prompt': prompt})
            row = {
                'model': self.model,
                'session': self.session,
                'at_s': round(g.k * 0.02, 2),
                'observation': observation,
                'latency_s': round(time.monotonic() - started, 3),
                'usage': reply.get('tokens'),
                'cost_usd': reply.get('cost'),
            }
            self.log.append(row)
            if reply['text'].strip() or not self.retry_empty_reply or attempt:
                break
            row.update(result='空回复，保持 OFF 重试一次', end_s=round(g.k * 0.02, 2))
            started = time.monotonic()
            prompt += ' \nYour previous reply had no text. Output one short JSON command with one frame.'
        try:
            obj = self.parse(reply['text'], g)
        except (ValueError, TypeError, KeyError):
            row['rejected_text'] = reply['text'][:2000]
            raise
        row['decision'] = obj
        self.current = obj
        self.first = g.k + 1  # first frame arms the controller again
        self.expiry = self.first + round(obj['seconds'] / 0.02)
        if obj['action'] == 'stop':
            row.update(result='模型主动结束', end_s=round(g.k * 0.02, 2))
            g.finish('model_stop', obj['reason'])
        else:
            g.event('model_action', obj['action'] + ' · ' + obj['reason'])

    def command(self, g):
        if self.current is None:
            return Mode.OFF, 0, 0, 0
        if g.k < self.first:
            return Mode.ARM, 0, 0, 0
        a = self.current
        name = a['action']
        reason = None
        if g.k >= self.expiry:
            reason = '动作到期'
        elif name in ('drive', 'reverse'):
            if self.near:
                reason = '近距信标触发，停车等待复核'
            elif g.k % 5 == 0:
                gap = min(ranges(g.r)[abs(ANGLES) < 0.25]) if name == 'drive' else g.rear_range()
                if gap is not None and gap < 0.19:
                    reason = '近距保护停车'
        if reason:
            self.log[-1].update(result=reason, end_s=round(g.k * 0.02, 2))
            self.current = None
            g.event('model_wait', reason + '；解除驱动等待模型')
            return Mode.OFF, 0, 0, 0
        if name in ('drive', 'reverse'):
            cmd = (
                Mode.DRIVE,
                round(a['speed_mm_s']) * (1 if name == 'drive' else -1),
                -round(a['steer_deg'] * 1000),
                0,
            )
        else:
            gait = {'left': 2, 'right': 3, 'centre': 0}.get(a.get('side'), 0)
            if name == 'scan':
                gait = 2 if g.k - self.first < (self.expiry - self.first) / 2 else 3
            cmd = (Mode.SAMPLE, 0, 0, gait)
        return cmd
