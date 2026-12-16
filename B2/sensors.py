# SPDX-License-Identifier: MIT
"""Thermal imager, manual range projection and traceable bench measurements."""

import argparse
import csv
import hashlib
import json
import math
import time
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from wire import FIELDS, Controller, Mode

W, H = 160, 120
Y, X = np.mgrid[:H, :W]
FOCAL = W / (2 * math.tan(math.radians(57 / 2)))
CX = (W - 1) / 2
COLOURS = np.array(
    [
        [10, 13, 37],
        [41, 23, 81],
        [89, 28, 113],
        [154, 40, 106],
        [216, 64, 61],
        [248, 118, 27],
        [255, 183, 40],
        [255, 229, 129],
        [255, 254, 232],
    ]
)
LUT = np.asarray(
    [np.interp(np.arange(256), np.linspace(0, 255, len(COLOURS)), col) for col in COLOURS.T], dtype=np.uint8
).T
UNITS = {'ppm': 'ppm', 'temp_centi': '0.01°C', 'rh_centi': '0.01%RH', 'thermal_c': '°C'}


def reference_image(angle, distance, t):
    """Procedural reference patch for a laboratory target, never camera data."""
    a = (
        21.0
        + 1.0 * np.sin(X / 7 + Y / 16)
        + 0.58 * np.cos(Y * 0.37 - X / 21)
        + 0.5 * np.cos(Y * 0.12 + X / 16)
    )
    a += 0.28 * np.sin(X * 113 + Y * 59 + t * 4)
    a += np.where(Y > 91 - abs(X - 80) * 0.26, 2 + 1.2 * np.cos(X * 0.11), 0.0)
    a -= 2 * ((X // 27 + Y // 35) % 2) * (Y < 70)
    if abs(angle) < 0.80:
        u = CX - FOCAL * math.tan(angle)
        r = np.clip(FOCAL * 0.14 / max(distance, 0.1), 3, 38)
        v = 56 + 4 * math.sin(t * 0.13)
        a += 15 * np.exp(-0.5 * (((X - u) / r) ** 2 + ((Y - v) / (r * 1.30)) ** 2))
        a += 3.5 * np.exp(-0.55 * (((X - u + 1.1 * r) / r) ** 2 + ((Y - v - 1.4 * r) / r) ** 2))
    return a


def tlinear(path):
    """Read one complete, headerless, little-endian TLinear 0.01 K frame."""
    raw = Path(path).read_bytes()
    if len(raw) != W * H * 2:
        raise ValueError('Expected 160x120 uint16 little-endian TLinear')
    pixels = np.frombuffer(raw, dtype='<u2').reshape(H, W).astype(float) * 0.01 - 273.15
    if np.min(pixels) < -50 or np.max(pixels) > 200:
        raise ValueError('Bad frame or TLinear scale')
    return pixels


def visible_reference(angle, distance):
    """Pinhole projection of a synthetic checkerboard and heat pad, 57° FOV."""
    img = Image.new('RGB', (640, 480), '#4b575b')
    draw = ImageDraw.Draw(img)
    for x in range(0, 640, 80):
        for y in range(0, 480, 80):
            draw.rectangle((x, y, x + 79, y + 79), fill=['#384449', '#46555b'][(x // 80 + y // 80) % 2])
    draw.polygon([(0, 350), (640, 350), (640, 480), (0, 480)], fill='#28373e')
    for x in range(-100, 810, 65):
        draw.line((320 + (x - 320) * 0.55, 350, x, 480), fill='#687477', width=2)
    if abs(angle) < 1.0:
        x = 320 - FOCAL * 4 * math.tan(angle)
        y = 230
        r = max(6, min(124, FOCAL * 0.14 / max(distance, 0.10) * 4))
        left = x - 2.5 * r
        top = y - 2.5 * r
        for i in range(5):
            for j in range(5):
                draw.rectangle(
                    (left + i * r, top + j * r, left + (i + 1) * r, top + (j + 1) * r),
                    fill=('#dae4df', '#14212c')[(i + j) % 2],
                )
        draw.ellipse((x - r, y - r, x + r, y + r), fill='#f49932', outline='#fcd286', width=3)
        draw.line((x - 0.6 * r, y, x + 0.6 * r, y), fill='#452900', width=3)
        draw.line((x, y - 0.6 * r, x, y + 0.6 * r), fill='#452900', width=3)
    fp = BytesIO()
    img.save(fp, format='JPEG', quality=86)
    return fp.getvalue()


def head_inputs(folder):
    """External acquisition computer: fresh visible image plus numeric acoustic level.

    The camera file is decoded and re-encoded; no original metadata is retained.
    Neither channel shares bandwidth with the MCU control port.
    """
    photo = db = None
    if not folder:
        return photo, db
    try:
        path = folder / 'visible.jpg'
        info = path.stat()
        if 0 <= time.time() - info.st_mtime <= 1 and info.st_size <= 6_000_000:
            with Image.open(path) as im:
                if im.format == 'JPEG' and im.width * im.height <= 12_000_000:
                    im.thumbnail((960, 720))
                    buf = BytesIO()
                    im.convert('RGB').save(buf, format='JPEG', quality=87)
                    photo = buf.getvalue()
    except (OSError, ValueError, Image.DecompressionBombError):
        pass
    try:
        path = folder / 'level.json'
        info = path.stat()
        if 0 <= time.time() - info.st_mtime <= 1 and info.st_size <= 1024:
            value = float(json.loads(path.read_text())['rms_dbfs'])
            if -150 <= value <= 0:
                db = round(value, 1)
    except (OSError, ValueError, TypeError, KeyError):
        pass
    return photo, db


def thermal(frame):
    if frame.shape != (H, W) or not np.isfinite(frame).all():
        raise ValueError('Invalid thermal frame')
    # Ignore a single hot pixel: find a contiguous neighbourhood around the
    # warmest 3x3 mean. Positive bearing is to the operator's left (+Y).
    mean = sum(frame[i : i + H - 2, j : j + W - 2] for i in range(3) for j in range(3)) / 9
    v, u = np.unravel_index(mean.argmax(), mean.shape)
    peak = float(mean[v, u])
    ambient = float(np.median(frame))
    spot = None
    if peak - ambient >= 5:
        weights = np.maximum(frame - (peak + ambient) * 0.5, 0.0) * (
            (X - u - 1) ** 2 + (Y - v - 1) ** 2 < 14**2
        )
        if np.count_nonzero(weights) >= 12:
            px = float((weights * X).sum() / weights.sum())
            py = float((weights * Y).sum() / weights.sum())
            spot = {
                'u': round(px, 2),
                'v': round(py, 2),
                'bearing': round(math.degrees(math.atan2(CX - px, FOCAL)), 2),
            }
    image = Image.fromarray(LUT[np.clip((frame - 17.0) * 255 / 21, 0, 255).astype(np.uint8)])
    fp = BytesIO()
    image.save(fp, format='PNG')
    return {'peak': round(peak, 2), 'background': round(ambient, 2), 'spot': spot}, fp.getvalue()


def localize(t, distance, bearing, label):
    """B02 odometry datum to camera, using indicated J01 angle and manual range."""
    if not (
        math.isfinite(distance) and 0.05 <= distance <= 12 and math.isfinite(bearing) and abs(bearing) <= 28.5
    ):
        raise ValueError('距离须为 0.05–12 m，视场角须在 ±28.5° 内')
    if (
        t['faults']
        or (t['valid'] & 7) != 7
        or t['mode'] not in (Mode.LISTEN, Mode.SAMPLE, Mode.ARM)
        or abs(t['speed']) > 10
    ):
        raise ValueError('待无故障且停稳后再标记')
    if not isinstance(label, str) or not label.strip() or len(label) > 40:
        raise ValueError('请填写简短备注')
    yaw = math.radians(t['yaw_mdeg'] * 0.001)
    optical = yaw - math.radians(t['joints'][0] * 0.001)
    ray = optical + math.radians(bearing)
    x = 0.001 * t['x_mm'] + 0.156 * math.cos(yaw) + 0.164 * math.cos(optical)
    y = 0.001 * t['y_mm'] + 0.156 * math.sin(yaw) + 0.164 * math.sin(optical)
    return {
        'ms': t['ms'],
        'label': label.strip(),
        'bearing': round(bearing, 2),
        'manual_range_m': distance,
        'x': round(x + distance * math.cos(ray), 3),
        'y': round(y + distance * math.sin(ray), 3),
        'origin_x': round(x, 3),
        'origin_y': round(y, 3),
        'ppm': t['ppm'],
        'payout_mm': t['payout_mm'],
        'allowance_m': round(t['sigma_mm'] * 0.001 + 0.10 + distance * math.tan(math.radians(4)), 3),
    }


def fit(source):
    """Fit from reference pairs; withhold distinct CHECK observations for grading."""
    with source.open(encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise ValueError('No calibration records')
    result = {'file_sha256': hashlib.sha256(source.read_bytes()).hexdigest(), 'coefficients': {}}
    for key in sorted({r['channel'] for r in rows}):
        if key not in UNITS:
            raise ValueError('Unknown calibration channel: ' + key)
        subsets = {'fit': [], 'check': []}
        for row in rows:
            if row['channel'] != key:
                continue
            if row['subset'] not in subsets:
                raise ValueError('Use fit or check')
            values = [float(row[k]) for k in ('reading', 'reference')]
            if not np.isfinite(values).all():
                raise ValueError('Non-finite calibration value')
            subsets[row['subset']].append(values)
        if len(subsets['fit']) < 3 or len(subsets['check']) < 2:
            raise ValueError('Need 3 fit and 2 check points per channel')
        x, y = np.array(subsets['fit']).T
        if np.ptp(x) <= 0:
            raise ValueError('Calibration needs a nonzero span')
        a, b = np.linalg.lstsq(np.c_[x, np.ones_like(x)], y, rcond=None)[0]
        if a <= 0:
            raise ValueError('Non-positive calibration slope')
        vx, vy = np.array(subsets['check']).T
        error = a * vx + b - vy
        result['coefficients'][key] = {
            'gain': float(a),
            'offset': float(b),
            'unit': UNITS[key],
            'span': [x.min(), x.max()],
            'check_rmse': float(np.sqrt(np.mean(error**2))),
            'check_max': float(abs(error).max()),
            'n_check': len(vx),
        }
    return result


def corrected(channel, x, coeff):
    if x is None or channel not in coeff:
        return x
    p = coeff[channel]
    if np.min(x) < p['span'][0] or np.max(x) > p['span'][1]:
        raise ValueError(f'{channel}: 超出标定范围')
    return p['gain'] * x + p['offset']


def capture(port, seconds, dest):
    if not math.isfinite(seconds) or not 0 < seconds <= 3600:
        raise ValueError('duration 0–3600 s')
    # Open a new log; never overwrite an earlier bench session.
    with Controller(port=port) as board, dest.open('x', encoding='utf-8-sig', newline='') as f:
        fields = ['utc', 'source', *FIELDS]
        out = csv.DictWriter(f, fieldnames=fields, extrasaction='ignore', lineterminator='\n')
        out.writeheader()
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            begin = time.monotonic()
            r = board.request(Mode.OFF)
            if r['mode'] not in (Mode.OFF, Mode.TRIP) or r['pwm'] or r['winch']:
                raise RuntimeError('Expected idle controller')
            out.writerow(dict(r, source='STM32_BENCH', utc=datetime.now(UTC).isoformat()))
            time.sleep(max(0, 0.020 - (time.monotonic() - begin)))
    return inspect_log(dest)


def inspect_log(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    if len(rows) < 2:
        raise ValueError('Insufficient samples')
    dt = np.diff([int(r['ms']) for r in rows])
    if np.any(dt <= 0):
        raise ValueError('Time reset, duplicate or reordered rows')
    if len({r['source'] for r in rows}) != 1:
        raise ValueError('Mixed signal sources')
    report = {
        'source': rows[0]['source'],
        'samples': len(rows),
        'longest_gap_ms': int(dt.max()),
        'fault_samples': sum(int(r['faults']) != 0 for r in rows),
        'channels': {},
    }
    for channel, bit in [
        ('bus_mv', 1),
        ('pull_cn', 1),
        ('current_ma', 1),
        ('temp_centi', 8),
        ('rh_centi', 8),
        ('ppm', 16),
    ]:
        x = np.array([float(r[channel]) for r in rows if r[channel] and int(r['valid']) & bit])
        if not np.isfinite(x).all():
            raise ValueError(channel)
        report['channels'][channel] = {
            'valid': int(x.size),
            'range': [float(x.min()), float(x.max())] if x.size else None,
        }
    return report


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--port', help='Read only: send OFF frames to a physical B2 controller')
    mode.add_argument('--fit', type=Path)
    mode.add_argument('--check', type=Path)
    mode.add_argument('--tlinear', type=Path)
    cli.add_argument('--output', type=Path)
    cli.add_argument('--seconds', type=float, default=30.0)
    args = cli.parse_args()
    if args.port:
        if not args.output:
            cli.error('--port requires --output capture.csv')
        result = capture(args.port, args.seconds, args.output)
    elif args.tlinear:
        result, picture = thermal(tlinear(args.tlinear))
        if args.output:
            args.output.write_bytes(picture)
    elif args.fit:
        result = fit(args.fit)
        if args.output:
            args.output.write_text(json.dumps(result, indent=2) + '\n')
    else:
        result = inspect_log(args.check)
    print(json.dumps(result, indent=2, ensure_ascii=False))
