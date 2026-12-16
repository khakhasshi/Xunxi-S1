# SPDX-License-Identifier: MIT
"""Virtual environment and instruments. Only this layer and the grader see CFD truth."""

import math
from dataclasses import dataclass
from functools import lru_cache
from itertools import product

import numpy as np
from foam import FIELDS, VENT
from rig import LENGTH, PERIOD
from sensors import reference_image, thermal

AMBIENT = 440.0
TAUS = np.array([0.80, 0.96, 0.72, 1.05])
DELAY = np.array([0.12, 0.22, 0.16, 0.26])
WEIGHTS = np.exp(-PERIOD / TAUS)


class Field:
    """Volume array [X,Y,Z,(T,Ux,Uy,Uz)] on a cell-centred Cartesian lattice."""

    def __init__(self, name, spacing_mm):
        with np.load(FIELDS / f'{name}_{spacing_mm}mm.npz') as f:
            self.low = f['low']
            self.h = float(f['spacing'])
            self.grid = f['field']
        self.shape = np.array(self.grid.shape[:3])
        self.high = self.low + self.h * self.shape

    def lookup(self, points, side=1):
        # Reflection is a physical mirror of the chamber, including its airflow.
        p = np.array(points, dtype=float) * [1, side, 1]
        if not np.isfinite(p).all() or np.any(p < self.low - 1e-8) or np.any(p > self.high + 1e-8):
            raise ValueError('Probe outside the CFD domain')
        r = (p - self.low) / self.h
        cells = np.clip(np.floor(r).astype(int), 0, self.shape - 1)
        if not np.isfinite(self.grid[tuple(np.moveaxis(cells, -1, 0))][..., 0]).all():
            raise ValueError('Probe inside the baffle')
        r = np.clip(r - 0.5, 0, self.shape - 1)
        idx = np.floor(r).astype(int)
        frac = r - idx
        out = np.zeros((*p.shape[:-1], 4))
        den = np.zeros(p.shape[:-1])
        for shift in product((0, 1), repeat=3):
            corner = np.minimum(idx + shift, self.shape - 1)
            val = self.grid[tuple(np.moveaxis(corner, -1, 0))]
            w = np.prod(np.where(shift, frac, 1 - frac), axis=-1) * np.isfinite(val[..., 0])
            out += w[..., None] * np.nan_to_num(val)
            den += w
        out /= den[..., None]
        out[..., 2] *= side
        return out

    def occluded(self, origin, target, side):
        line = np.linspace(origin, target, 200) * [1, side, 1]
        indices = np.clip(((line - self.low) / self.h).astype(int), 0, self.shape - 1)
        return not np.isfinite(self.grid[tuple(indices.T)][:, 0]).all()


@lru_cache(None)
def field(name, spacing_mm=60):
    return Field(name, spacing_mm)


@dataclass(frozen=True)
class Scenario:
    chamber: str
    side: int
    seed: int
    spacing_mm: int = 60

    @property
    def positive(self):
        return self.chamber not in ('clean', 'common')

    @property
    def medium(self):
        return field(self.chamber if self.positive else 'open', self.spacing_mm)

    @property
    def target(self):
        return np.array([VENT[0], self.side * VENT[1], VENT[2]])

    @property
    def strength(self):
        return (750.0, 1000.0, 1350.0, 1600.0)[self.seed % 4] if self.positive else 0.0

    def stimulus(self, points):
        v = self.medium.lookup(points, self.side)
        # The common-mode control raises all probes together, not a spatial source.
        return (v[..., 0] * self.strength + (110.0 if self.chamber == 'common' else 0.0)), v[..., 1:3]

    def camera(self, origin, true_yaw, measured_yaw):
        # Independent cues, including missing frames and misleading heat patches.
        # No range, CFD result, occlusion flag or scenario ID leaves this instrument.
        target = self.target.copy()
        if self.seed % 8 == 6 or not self.positive:
            target[1] *= -1
        if self.positive and self.seed % 8 in (2, 5, 7):
            return None
        if self.medium.occluded(origin, target, self.side):
            return None
        v = target - origin
        rng = np.random.default_rng(self.seed + 92)
        angle = math.atan2(v[1], v[0]) - true_yaw + math.radians(rng.normal(0, 1.1))
        ir, _ = thermal(reference_image(angle, math.hypot(*v[:2]), 0.0))
        if not ir['spot']:
            return None
        return measured_yaw + math.radians(ir['spot']['bearing'])

    def grade_gradient(self, front):
        # Independent reference: finite differences either side of the neutral nose.
        offset = np.eye(3)[:2] * 0.06
        return (self.stimulus(front + offset)[0] - self.stimulus(front - offset)[0]) / 0.12


class Instruments:
    """Seeded, synchronized four-channel SIL panel sampled on each controller tick."""

    def __init__(self, seed, frames):
        rng = np.random.default_rng(37001 + seed)
        self.offset = rng.normal(0, 40, 4)
        # A synthetic reference exposure leaves an unknown, fixed residual.
        self.zero = self.offset + rng.normal(0, 12, 4)
        self.lag = np.round(DELAY / PERIOD).astype(int)
        self.effective = np.zeros(4)
        self.history = np.zeros((frames, 4))
        t = np.arange(frames) * PERIOD
        self.fluctuation = 1 + 0.055 * np.sin(t * 0.48 + rng.uniform(0, 2 * math.pi))
        self.common = 12 * np.sin(t * 0.38 + rng.uniform(0, 2 * math.pi)) + rng.uniform(-0.42, 0.42) * t
        # Give the paired trials and longer closed-loop runs exactly the same
        # initial observations. Later motion must not change the random prefix.
        base = round(LENGTH / PERIOD)
        self.noise = rng.normal(0, 5, (base, 4))[:frames]
        self.ok = rng.uniform(size=(base, 4))[:frames] >= 0.025
        self.wind_error = rng.normal(0, 0.0025, (4, 4, 2))  # one independent vector per hold and node
        if frames > base:
            self.noise = np.vstack((self.noise, rng.normal(0, 5, (frames - base, 4))))
            self.ok = np.vstack((self.ok, rng.uniform(size=(frames - base, 4)) >= 0.025))
        # On one in 10 seeded trials B09 has an extended dropout.
        if seed % 10 == 9:
            self.ok[(t > 17) & (t < 25), 2] = False

    def read(self, k, ambient_excess, pumping):
        self.history[k] = ambient_excess * self.fluctuation[k] * np.asarray(pumping, dtype=bool)
        u = self.history[np.maximum(0, k - self.lag), np.arange(4)]
        self.effective = WEIGHTS * self.effective + (1 - WEIGHTS) * u
        return np.rint(AMBIENT + self.effective + self.common[k] + self.offset + self.noise[k]).astype(int)

    def replay(self, stimulus, pump):
        # Exact vectorization of the causal read() recurrence. Sensor lag is
        # applied before averaging; no samples beyond a window are consulted.
        indices = np.arange(len(pump))[:, None]
        # The current sample reaches the MCU *before* it returns its pump bit.
        v = (stimulus * self.fluctuation[:, None]) * np.r_[False, pump[:-1]][:, None]
        u = v[np.maximum(0, indices - self.lag), np.arange(4)]
        decay = WEIGHTS**indices
        signal = decay * np.cumsum((1 - WEIGHTS) * u / decay, axis=0)
        return np.rint(AMBIENT + signal + self.common[:, None] + self.offset + self.noise).astype(int)
