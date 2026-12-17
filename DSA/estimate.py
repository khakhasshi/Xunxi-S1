# SPDX-License-Identifier: MIT
"""Blind local gradient fit and search-sector ranking. No CFD or truth imports."""

import math
from dataclasses import dataclass

import numpy as np

NODES = ('H00', 'B03', 'B09', 'B13')
METHODS = ('A', 'B', 'C', 'D', 'E', 'A*', 'Ew', 'E0')
Y_GRID = np.linspace(-1.35, 1.35, 109)
PLANE_X = 3.0  # surveyed end wall; y of the opening is unknown
MIN_EXCESS = 38.0
MIN_BASELINE = 0.025
MIN_GRADIENT = 35.0


@dataclass(frozen=True)
class Window:
    time: float
    xy: np.ndarray
    ppm: np.ndarray
    good: np.ndarray


def reduce_window(clock, xy, ppm, valid, pump, end, duration=1.2):
    if np.any(np.diff(clock) <= 0):
        raise ValueError('Timestamps must increase')
    mask = (clock >= end - duration - 1e-7) & (clock < end - 1e-7)
    if mask.sum() < 0.8 * duration * 50:
        raise ValueError('Incomplete 50 Hz observation window')
    if not np.isfinite(xy[mask]).all():
        raise ValueError('Missing kinematic estimate')
    ok = valid[mask] & pump[mask, None] & np.isfinite(ppm[mask]) & (ppm[mask] >= 0) & (ppm[mask] <= 50000)
    readings = np.zeros(4)
    for j in range(4):
        x = ppm[mask, j][ok[:, j]]
        if len(x):
            readings[j] = np.median(x)
    return Window(
        float(clock[mask].mean()), xy[mask].mean(axis=0), readings, ok.sum(axis=0) >= 0.8 * duration * 50
    )


def centroid(x):
    return x - x.mean(axis=0)


def anomaly(view, head_only=False):
    mask = view.good.copy()
    if head_only:
        mask[1:] = False
    if mask.sum() < (1 if head_only else 3):
        return False
    return bool(np.median(view.ppm[mask]) - 440.0 >= MIN_EXCESS)


def static_fit(view):
    good = view.good
    if good.sum() < 3:
        return None
    xy = centroid(view.xy[good])
    c = centroid(view.ppm[good])
    singular = np.linalg.svd(xy, compute_uv=False)
    if singular[-1] < MIN_BASELINE:
        return None
    # Robust fit with a free intercept. Keep 12 ppm as a calibration noise
    # floor even when a small number of samples happen to fit exactly.
    a = np.column_stack((np.ones(len(c)), xy))
    w = np.ones(len(c))
    for _ in range(4):
        normal = a.T @ (w[:, None] * a)
        if np.linalg.cond(normal) > 1e6:
            return None
        params = np.linalg.solve(normal, a.T @ (w * c))
        residual = c - a @ params
        w = np.minimum(1.0, 20.0 / np.maximum(1e-9, abs(residual)))
    sd = max(12.0, float(np.linalg.norm(residual) / math.sqrt(max(1, len(c) - 3))))
    return (
        float(params[1]),
        float(params[2]),
        float(sd * math.sqrt(np.linalg.inv(normal)[2, 2])),
        float(singular[-1]),
    )


def paired_fit(windows, head_only=False):
    """A–B–A: remove per-node offset, then remove frame-wide variation.

    Nose-only ablation cannot remove common drift and has no axial estimate.
    """
    a, b, c = windows
    good = a.good & b.good & c.good
    if not a.time < b.time < c.time:
        raise ValueError('ABA timestamps must increase')
    f = (b.time - a.time) / (c.time - a.time)
    delta_xy = (1 - f) * a.xy + f * c.xy - b.xy
    dc = (1 - f) * a.ppm + f * c.ppm - b.ppm
    if head_only:
        lever = delta_xy[0, 1]
        if not good[0] or abs(lever) < 0.05:
            return None
        return 0.0, float(dc[0] / lever), float(4 / abs(lever)), float(abs(lever))
    if good.sum() < 3:
        return None
    # Use the average of the two sides for the longitudinal nuisance term.
    x = centroid((a.xy[good, 0] + 2 * b.xy[good, 0] + c.xy[good, 0]) * 0.25)
    if np.linalg.norm(x) < 0.25:
        return None
    mean_c = (a.ppm[good] + 2 * b.ppm[good] + c.ppm[good]) * 0.25
    gx = float(x @ centroid(mean_c) / (x @ x))
    diff = centroid(delta_xy[good])
    v = centroid(dc[good]) - gx * diff[:, 0]
    dy = diff[:, 1]
    lever = float(np.linalg.norm(dy))
    if lever < 0.07:
        return None
    gy = float(dy @ v / (dy @ dy))
    scatter = float(np.linalg.norm(v - gy * dy) / math.sqrt(len(v) - 2))
    return gx, gy, max(4.0, scatter) / lever, lever


def estimate(method, neutral, holds, wind=None, ray=None, *, plane_x=PLANE_X):
    """Answer two questions separately: where does it increase; which side to inspect?

    All inputs are sensor-domain observations, surveyed plane and proprioception.
    A* is a moving head-only ablation; E has anemometers and optional thermal bearing.
    """
    if method not in METHODS:
        raise ValueError(method)
    head_only = method in ('A', 'A*')
    answer = {
        'method': method,
        'anomaly': anomaly(neutral, head_only),
        'gradient': None,
        'gradient_side': 0,
        'side': 0,
        'hint_y_m': None,
        'reason': 'below_threshold',
        'lateral_lever_m': 0.0,
        'uncertainty_ppm_m': None,
        'left_score': None,
        'profile': None,
        'wind_used': False,
        'thermal_used': False,
    }

    def skip(reason):
        answer['reason'] = reason
        return answer

    enough = neutral.good[0] if head_only else neutral.good.sum() >= 3
    if not enough:
        return skip('missing_nodes')
    if not answer['anomaly']:
        return answer
    if method == 'A':
        return skip('single_point')
    if method in ('B', 'C'):
        stable = Window(
            holds[-1].time,
            np.mean([v.xy for v in holds], axis=0),
            np.mean([v.ppm for v in holds], axis=0),
            np.logical_and.reduce([v.good for v in holds]),
        )
        fit = static_fit(stable)
    else:
        fit = paired_fit(holds, head_only=method == 'A*')
    if fit is None:
        return skip('poor_geometry')
    gx, gy, sigma, lever = fit
    answer.update(gradient=[gx, gy], lateral_lever_m=lever, uncertainty_ppm_m=sigma)
    if abs(gy) < max(MIN_GRADIENT, 1.65 * sigma):
        return skip('weak_gradient')
    answer['gradient_side'] = 1 if gy > 0 else -1
    if not neutral.good[0]:
        return skip('missing_nose')
    x, y = neutral.xy[0]
    distance = plane_x - x
    excess = float(neutral.ppm[0] - 440.0)
    if distance <= 0 or excess < MIN_EXCESS:
        return skip('low_nose_signal')
    # A simple Gaussian cross-section model, not a lookup of the CFD scene.
    # Unknown mixing and plume width are a source of systematic position error.
    ux, uy = -0.08, 0.0
    if method in ('E', 'E0', 'Ew'):
        if wind is None or np.shape(wind) != (4, 4, 2):
            return skip('missing_wind')
        if not np.isfinite(wind[0] if method == 'E0' else wind).all():
            return skip('missing_wind')
        # A single straight sample can hide a shear layer. Reject a projection
        # when the same anemometer sees incompatible vectors on opposite sweeps.
        # E0 keeps the original neutral-only model as an explicit ablation.
        if method != 'E0' and np.ptp(wind, axis=0).max() > 0.025:
            return skip('wind_shear')
        u = wind[0, neutral.good]
        if np.ptp(u[:, 0]) > 0.026 or np.ptp(u[:, 1]) > 0.023:
            return skip('inconsistent_wind')
        ux, uy = np.median(u, axis=0)
        if ux > -0.03:
            return skip('inconsistent_wind')
        answer['wind_used'] = True
    dispersion = 0.02 + 2 * 0.003 * distance / abs(ux)
    gas_y = y + dispersion * gy / excess + distance * uy / ux
    width = math.hypot(0.16, dispersion * sigma / excess)
    log_w = -0.5 * ((Y_GRID - gas_y) / width) ** 2
    if method in ('E', 'E0') and ray is not None:
        if not math.isfinite(ray) or abs(ray) > math.radians(55):
            return skip('bad_bearing')
        heat_y = y + distance * math.tan(ray)
        if abs(heat_y - gas_y) > max(0.45, 2.5 * width):
            return skip('conflict')
        log_w += -0.5 * ((Y_GRID - heat_y) / 0.125) ** 2
        answer['thermal_used'] = True
    w = np.exp(log_w - log_w.max())
    w /= w.sum()
    left = float(w[Y_GRID > 1e-6].sum() + 0.5 * w[abs(Y_GRID) <= 1e-6].sum())
    answer.update(left_score=left, profile=w.tolist())
    if 0.20 < left < 0.80:
        return skip('ambiguous')
    answer.update(side=1 if left >= 0.80 else -1, hint_y_m=float(w @ Y_GRID), reason='review')
    return answer
