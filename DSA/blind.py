# SPDX-License-Identifier: MIT
"""Standalone estimator entry point. Requires NumPy only; no model, scene, simulator or source metadata."""

import argparse
import json
from pathlib import Path

import numpy as np
from estimate import NODES, Window, estimate
from docking import validate_sites


def observe(data, method='E'):
    if set(data) != {'sites', 'windows', 'wind_m_s', 'bearing_rad'}:
        raise ValueError('Expected sites, windows, wind_m_s, bearing_rad only')
    validate_sites(data['sites'])
    windows = []
    for row in data['windows']:
        if set(row) != {'time_s', 'estimated_xy_m', 'calibrated_ppm', 'good'}:
            raise ValueError('Unexpected window fields')
        clock = float(row['time_s'])
        xy = np.array(row['estimated_xy_m'], dtype=float)
        ppm = np.array(row['calibrated_ppm'], dtype=float)
        good = np.array(row['good'])
        if xy.shape != (4, 2) or ppm.shape != (4,) or good.shape != (4,) or good.dtype != np.bool_:
            raise ValueError('Four positions, four readings and four boolean validity flags are required')
        if not (np.isfinite(xy).all() and np.isfinite(clock) and np.isfinite(ppm[good]).all()):
            raise ValueError('Invalid sample')
        if np.any((ppm[good] < 0) | (ppm[good] > 50000)):
            raise ValueError('CO2 out of range')
        windows.append(Window(clock, xy, ppm, good))
    if len(windows) != 4 or not np.all(np.diff([v.time for v in windows]) > 0):
        raise ValueError('Expected four chronological observations: neutral + three holds')
    air = data['wind_m_s']
    return estimate(
        method,
        windows[0],
        windows[1:],
        None if air is None else np.asarray(air, dtype=float),
        data['bearing_rad'],
    )


def export_observation(windows, wind, bearing, out, sites=NODES):
    validate_sites(sites)
    data = {
        'sites': sites,
        'wind_m_s': np.asarray(wind).tolist(),
        'bearing_rad': bearing,
        'windows': [
            {
                'time_s': w.time,
                'estimated_xy_m': w.xy.tolist(),
                'calibrated_ppm': w.ppm.tolist(),
                'good': w.good.tolist(),
            }
            for w in windows
        ],
    }
    out.write_text(json.dumps(data, indent=2, allow_nan=False) + '\n')
    return data


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path', type=Path)
    parser.add_argument('--method', choices=['D', 'E', 'A*', 'E0', 'Ew'], default='E')
    args = parser.parse_args()
    estimate_data = observe(json.loads(args.path.read_text()), args.method)
    print(json.dumps({k: v for k, v in estimate_data.items() if k != 'profile'}, indent=2, allow_nan=False))
