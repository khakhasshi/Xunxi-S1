# SPDX-License-Identifier: MIT
"""Render recorded MuJoCo states, including time-aligned drive and contact data."""

import argparse
import glob
import json
import os
from functools import lru_cache
from itertools import pairwise
from pathlib import Path

import av
import mujoco as mj
import numpy as np
from land import SAMPLE_DT, YAW
from model import DRIVES, SPINE, load
from PIL import Image, ImageDraw, ImageFont
from run import RESULTS

W, H, FPS = 1920, 1080, 25
TOP, VIEW = 122, 670
PANEL, ROW = 350, 286
NAVY, WHITE, SUB = '#102534', '#EFF8FA', '#ABC4D0'
AQUA, ORANGE, INK = '#5EE0CE', '#FFB243', '#082C3B'
MODES = [('straight', '直列轮驱', ORANGE), ('wave', '纯侧摆', '#76BCFF'), ('land', '轮驱辅助侧摆', AQUA)]


@lru_cache(None)
def font(size, face):
    if face in ('normal', 'bold'):
        if os.environ.get('S1_CJK_FONT'):
            return ImageFont.truetype(os.environ['S1_CJK_FONT'], size)
        ff = glob.glob('/System/Library/AssetsV2/com_apple_MobileAsset_Font8/*/AssetData/PingFang.ttc')
        if ff:
            return ImageFont.truetype(ff[0], size, 11 if face == 'bold' else 3)
        choices = [
            '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',
            'C:/Windows/Fonts/msyh.ttc',
            '/System/Library/Fonts/Hiragino Sans GB.ttc',
        ]
        for path in choices:
            if Path(path).is_file():
                return ImageFont.truetype(path, size)
        raise ValueError('Set S1_CJK_FONT to a Chinese font file')
    for path in [
        '/System/Library/Fonts/Menlo.ttc',
        '/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf',
        'C:/Windows/Fonts/consola.ttf',
    ]:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return font(size, 'bold')


def txt(draw, x, y, s, size, c=WHITE, face='normal', align='lm'):
    draw.text((x, y), s, fill=c, font=font(size, face), anchor=align)


def line(scene, a, b, rgb, width=2.0):
    """Non-colliding scene annotations, appended *after* update_scene."""
    g = scene.geoms[scene.ngeom]
    mj.mjv_initGeom(
        g,
        mj.mjtGeom.mjGEOM_LINE,
        np.zeros(3),
        np.zeros(3),
        np.eye(3).ravel(),
        np.array((*rgb, 1.0), dtype=np.float32),
    )
    mj.mjv_connector(g, mj.mjtGeom.mjGEOM_LINE, width, np.array(a), np.array(b))
    scene.ngeom += 1


def shell(meta, compare):
    bg = Image.new('RGB', (W, H), NAVY)
    draw = ImageDraw.Draw(bg)
    for x in (56, 78):
        draw.line([(x, 40), (x + 17, 61), (x, 82)], fill=ORANGE, width=6, joint='curve')
    txt(draw, 120, 61, '寻息 S1', 49, WHITE, 'bold')
    draw.line((349, 28, 349, 94), fill='#47616F', width=2)
    title = '普通硬地行进    /    三种姿态对照' if compare else '普通硬地行进    /    轮驱辅助侧摆'
    txt(draw, 390, 41, title, 32, WHITE, 'bold')
    info = f'MuJoCo {meta["mujoco"]} 仿真    ·    自由基座    ·    {meta["bodies_excluding_world"]} 个运动刚体    ·    {meta["nv"]} 自由度'
    txt(draw, 391, 86, info, 23, SUB)
    if compare:
        for k, (name, label, color) in enumerate(MODES):
            r = meta['trials'][name]
            y = TOP + k * (ROW + 8)
            drive = f'轮缘指令 {r["speed_m_s"]:.2f} m/s' if r['speed_m_s'] else '轮轴自由滚动'
            draw.rectangle((0, y, 9, y + ROW), fill=color)
            txt(draw, 36, y + 45, label, 35, WHITE, 'bold')
            txt(draw, 36, y + 99, f'{r["swing_deg"]:g}°   /   {drive}', 22, SUB)
            txt(draw, 36, y + 166, '前进', 23, SUB)
            txt(draw, 36, y + 230, '速度', 23, SUB)
        txt(draw, 36, 1041, '共用标尺   /   质心前进量  (m)', 22, SUB)
        return bg
    for x in [616, 1394]:
        draw.line((x, 829, x, 1046), fill='#375263', width=2)
    txt(draw, 58, 844, '质心前进量', 25, SUB)
    txt(draw, 335, 844, '前向速度', 25, SUB)
    txt(draw, 58, 1018, '质心横向偏移', 23, SUB)
    txt(draw, 655, 843, '10 个偏航轴    /    角度', 25, WHITE, 'bold')
    for t, x, color in [('目标', 1090, ORANGE), ('仿真', 1232, AQUA)]:
        draw.line((x, 844, x + 30, 844), fill=color, width=5)
        txt(draw, x + 40, 844, t, 22, SUB)
    for limit in [-30, 0, 30]:
        y = 952 - int(limit * 2.24)
        draw.line((723, y, 1334, y), fill='#446271' if not limit else '#274655', width=2)
        txt(draw, 710, y, f'{limit}°', 18, SUB, 'mono', 'rm')
    for k, x in enumerate(np.linspace(725, 1332, 10)):
        txt(draw, x, 1046, np.array(SPINE)[YAW][k], 17, SUB, 'mono', 'mm')
    txt(draw, 1438, 843, '主动轴法向载荷    /    N', 25, WHITE, 'bold')
    for k, index in enumerate(DRIVES):
        y = 893 + k * 48
        txt(draw, 1438, y, f'B{index:02d}', 22, SUB, 'mono')
        draw.rounded_rectangle((1515, y - 6, 1768, y + 6), 5, fill='#315060')
    return bg


def progress(data, i):
    """Forward displacement and trailing 0.2 s COM velocity in the world frame."""
    # Avoid a negative zero on the numerical display while settling.
    return round(data['forward_m'][i], 2) + 0.0, round(data['vx_200ms'][i], 3) + 0.0


class Replay:
    def __init__(self, folder=RESULTS, compare=False):
        self.compare = compare
        self.history = {}
        for name in ('straight', 'wave', 'land') if compare else ('land',):
            with np.load(folder / (name + '.npz')) as data:
                self.history[name] = dict(data)
        self.a = self.history['land']
        summary = json.loads((folder / 'suite.json').read_text())
        self.r = summary['trials']['land']
        for data in self.history.values():
            np.testing.assert_allclose(data['t'], self.a['t'], atol=1e-8)
        self.m = load(visuals=True, dt=self.r['dt'], mu=self.r['mu'])
        self.d = mj.MjData(self.m)
        self.cam = mj.MjvCamera()
        self.cam.distance = 2.2
        self.cam.azimuth = 90.0
        self.cam.elevation = -64.0
        self.cam.orthographic = 1
        self.m.vis.global_.orthographic = 1
        self.m.vis.global_.fovy = 0.795
        self.width, self.height = W, VIEW
        if compare:
            self.cam.elevation = -58.0
            self.m.vis.global_.fovy = 0.665
            self.width, self.height = W - PANEL, ROW
        self.zoom = self.height / self.m.vis.global_.fovy
        self.background = shell(summary, compare)

    def scene(self, renderer, data, i, center):
        com = data['com'][i]
        # Playback alone restores qpos. The integrator in land.run starts at
        # rest and never writes a root pose, trajectory or external force.
        self.d.time = data['t'][i]
        self.d.qpos[:] = data['qpos'][i]
        self.d.qvel[:] = data['qvel'][i]
        self.d.ctrl[:] = data['tau'][i]
        mj.mj_forward(self.m, self.d)
        assert np.max(abs(self.d.subtree_com[1] - com)) < 1e-8
        self.cam.lookat[:] = [center, 0, 0.036]
        renderer.update_scene(self.d, camera=self.cam)
        sc = renderer.scene
        for x in np.arange(np.floor(center) - 2.0, np.floor(center) + 3.0, 0.125):
            line(sc, (x, 0, 0.0007), (x + 0.056, 0, 0.0007), (0.16, 0.32, 0.38), 2.2)
        trace = data['com'][max(0, i - 720) : i + 1 : 6]
        for a, b in pairwise(trace):
            if np.linalg.norm(a[:2] - b[:2]) > 1e-6:
                line(sc, (*a[:2], 0.0012), (*b[:2], 0.0012), (0.0, 0.43, 0.43), 4.0)
        img = Image.fromarray(renderer.render())
        if self.compare:
            return img
        draw = ImageDraw.Draw(img)
        txt(
            draw,
            51,
            42,
            f'摆幅 {self.r["swing_deg"]:g}°    周期 {self.r["period_s"]:g} s    相位差 36°    摩擦系数 {self.r["mu"]:.2f}',
            23,
            INK,
            'bold',
        )
        txt(draw, 1460, 42, '目标线', 22, INK, 'bold')
        for x in (1548, 1570, 1592):
            draw.line((x, 42, x + 12, 42), fill='#3F88A3', width=4)
        txt(draw, 1637, 42, '质心轨迹', 22, INK, 'bold')
        draw.line((1746, 42, 1803, 42), fill='#009F9F', width=5)
        txt(draw, 1874, 42, '+X →', 22, INK, 'bold', 'rm')
        # X ruler attached to the world, orthographic camera moves only along X.
        start = round(com[0] * 10)
        for tick in range(start - 12, start + 13):
            u = round(W / 2 + self.zoom * (tick / 10 - com[0]))
            if not 45 < u < W - 45:
                continue
            major = tick % 5 == 0
            draw.line((u, VIEW - 23, u, VIEW - (43 if major else 33)), fill=INK, width=2)
            if major:
                txt(draw, u, VIEW - 62, f'{tick / 10:g} m', 20, INK, 'mono', 'mm')
        return img

    def comparison(self, renderer, frame, draw, i):
        # A single moving world window shared by all three independent trials.
        center = np.mean([a['com'][i, 0] for a in self.history.values()])
        mid = PANEL + self.width / 2
        for k, (key, _, color) in enumerate(MODES):
            data = self.history[key]
            y = TOP + k * (ROW + 8)
            frame.paste(self.scene(renderer, data, i, center), (PANEL, y))
            x, v = progress(data, i)
            txt(draw, 314, y + 166, f'{x:.2f} m', 36, color, 'mono', 'rm')
            txt(draw, 314, y + 230, f'{v:.3f} m/s', 29, WHITE, 'mono', 'rm')
            # Fiducial points at that row's instantaneous COM abscissa.
            u = round(mid + (data['com'][i, 0] - center) * self.zoom)
            b = y + ROW - 1
            draw.polygon([(u - 12, b), (u + 12, b), (u, b - 18)], fill=color, outline=INK, width=2)
        dx = center - self.a['com'][0, 0]
        for tick in range(round(dx * 10) - 20, round(dx * 10) + 21):
            u = round(mid + (tick / 10 - dx) * self.zoom)
            if not PANEL + 24 < u < W - 24:
                continue
            major = tick % 5 == 0
            draw.line((u, 1000, u, 1020 if major else 1010), fill=SUB, width=2)
            if major:
                txt(draw, u, 1047, f'{tick / 10:g}', 22, WHITE, 'mono', 'mm')

    def frame(self, renderer, i):
        frame = self.background.copy()
        draw = ImageDraw.Draw(frame)
        a = self.a
        t = a['t'][i]
        title = (
            '落地静置'
            if t < self.r['settle_s'] - 0.0001
            else ('渐进启动' if t < self.r['from_s'] - 0.0001 else '行进观测')
        )
        txt(draw, 1340, 60, title, 27, AQUA, 'bold')
        txt(draw, 1865, 59, f'{t:05.2f} / {self.r["duration_s"]:.0f}.00 s', 28, WHITE, 'mono', 'rm')
        if self.compare:
            self.comparison(renderer, frame, draw, i)
            return frame
        frame.paste(self.scene(renderer, a, i, a['com'][i, 0]), (0, TOP))
        draw.rectangle((0, TOP + VIEW - 4, W * t / self.r['duration_s'], TOP + VIEW), fill=ORANGE)
        x, speed = progress(a, i)
        txt(draw, 53, 927, f'{x:.2f}', 61, WHITE, 'mono')
        txt(draw, 229, 938, 'm', 26, SUB, 'mono')
        txt(draw, 325, 927, f'{speed:.3f}', 58, AQUA, 'mono')
        txt(draw, 531, 938, 'm/s', 23, SUB, 'mono')
        txt(draw, 561, 1018, f'{a["com"][i, 1] * 1000:+.1f} mm', 27, WHITE, 'mono', 'rm')
        for k, color, wd in [('target', ORANGE, 3), ('q', AQUA, 4)]:
            values = np.degrees(a[k][i, : len(SPINE)][YAW])
            points = [(x, 952 - v * 2.24) for x, v in zip(np.linspace(725, 1332, 10), values, strict=True)]
            draw.line(points, fill=color, width=wd, joint='curve')
            for x, y in points:
                r = 7 if k == 'target' else 4
                draw.ellipse((x - r, y - r, x + r, y + r), fill=color)
        load = a['loads'][max(0, i - round(0.20 / SAMPLE_DT) + 1) : i + 1].mean(axis=0)
        for k, index in enumerate(DRIVES):
            f = load[index]
            y = 893 + k * 48
            if f > 0.02:
                draw.rounded_rectangle((1515, y - 6, 1515 + min(1.0, f / 20) * 253, y + 6), 5, fill=AQUA)
            txt(draw, 1864, y, f'{f:4.1f}', 23, WHITE, 'mono', 'rm')
        return frame


def main(preview=False, compare=False):
    view = Replay(compare=compare)
    total = round(view.r['duration_s'] * FPS)
    stride = round(1.0 / (SAMPLE_DT * FPS))
    assert abs(stride * SAMPLE_DT * FPS - 1) < 1e-8
    stem = 'S1_gaits' if compare else 'S1_land_MuJoCo'
    with mj.Renderer(view.m, height=view.height, width=view.width) as renderer:
        if preview:
            outdir = RESULTS / 'runs'
            outdir.mkdir(exist_ok=True)
            for index in (0, 1060, 1320, 2300, 2896):
                view.frame(renderer, index).resize((1152, 648), Image.Resampling.LANCZOS).save(
                    outdir / f'{stem}_{index}.png'
                )
            return
        dest = RESULTS / (stem + '.mp4')
        with av.open(str(dest), 'w', options={'movflags': '+faststart'}) as out:
            title = '三种姿态对照' if compare else '轮驱辅助侧摆'
            out.metadata.update(
                title='寻息 S1 / MuJoCo 普通硬地行进仿真 / ' + title,
                copyright='2026 khakhasshi and Xunxi S1 contributors | CC BY 4.0',
            )
            stream = out.add_stream('libx264', rate=FPS)
            stream.cctx.width = W
            stream.cctx.height = H
            stream.cctx.pix_fmt = 'yuv420p'
            stream.cctx.options = {'crf': '17', 'preset': 'fast'}
            for n in range(total):
                frame = view.frame(renderer, n * stride)
                if n == 265:
                    frame.save(RESULTS / ('gaits.png' if compare else 'frame.png'))
                video = av.VideoFrame.from_ndarray(np.asarray(frame), format='rgb24')
                for packet in stream.encode(video):
                    out.mux(packet)
            for packet in stream.encode():
                out.mux(packet)
    with av.open(str(dest)) as clip:
        v = clip.streams.video[0]
        assert (v.frames, v.cctx.width, v.cctx.height) == (total, W, H) and not clip.streams.audio
        print(f'{dest.name}: {v.frames} frames, {total / FPS:g}s, no audio')


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--preview', action='store_true')
    cli.add_argument('--compare', action='store_true', help='Synchronize all three gaits on the same X scale')
    main(**vars(cli.parse_args()))
