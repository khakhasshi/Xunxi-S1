# SPDX-License-Identifier: MIT
"""Live MuJoCo integration. macOS: use mjpython, not the regular python binary."""

import argparse
import queue
import time

import mujoco as mj
import mujoco.viewer
from land import CONTROL_DT, SAMPLE_DT, Control
from model import load
from run import CASES

MODES = ('land', 'straight', 'wave', 'fast_mismatch', 'staged')


def live(initial, seconds):
    m = load(visuals=True)
    d = mj.MjData(m)
    keys = queue.SimpleQueue()
    paused = False
    elapsed = 0.0

    def reset(mode):
        mj.mj_resetData(m, d)
        mj.mj_forward(m, d)
        CASES[mode].check()
        return CASES[mode], Control(m, CASES[mode])

    cfg, ctrl = reset(initial)
    with mujoco.viewer.launch_passive(
        m, d, key_callback=keys.put, show_left_ui=False, show_right_ui=False
    ) as window:
        with window.lock():
            cam = window.cam
            cam.type = mj.mjtCamera.mjCAMERA_TRACKING
            cam.trackbodyid = m.body('H00').id
            cam.azimuth = 90.0
            cam.elevation = -62.0
            cam.distance = 2.30
            cam.lookat[:] = d.subtree_com[ctrl.root]
        while window.is_running():
            start = time.monotonic()
            while not keys.empty():
                key = keys.get_nowait()
                if ord('1') <= key <= ord('0') + len(MODES):
                    cfg, ctrl = reset(MODES[key - ord('1')])
                    paused = False
                    # Number shortcuts in some viewer builds toggle geom groups.
                    with window.lock():
                        window.opt.geomgroup[2] = 1
                        cam.lookat[:] = d.subtree_com[ctrl.root]
                if key == ord('R'):
                    cfg, ctrl = reset(cfg.label)
                if key == ord('P'):
                    paused = not paused
                if key == ord('Q'):
                    return
            if not paused:
                for _ in range(15):
                    if d.time < 1e-10:
                        ctrl.filtered = 0.0
                    ctrl.set_torques(d)
                    if round(d.time / CONTROL_DT) % round(SAMPLE_DT / CONTROL_DT) == 0:
                        mj.mj_forward(m, d)
                    mj.mj_step(m, d, nstep=round(CONTROL_DT / cfg.dt))
                elapsed += 15 * CONTROL_DT
                if d.warning.number.any():
                    raise RuntimeError(d.warning.number.tolist())
            if seconds is not None and elapsed >= seconds:
                return
            x, y, _ = d.subtree_com[ctrl.root]
            window.set_texts(
                [
                    (
                        None,
                        mj.mjtGridPos.mjGRID_TOPLEFT,
                        f'XUNXI S1    |    {cfg.label}   ' + ('[paused]' if paused else ''),
                        f't {d.time:.1f} s    x {x:+.2f} m    y {y:+.3f} m',
                    ),
                    (
                        None,
                        mj.mjtGridPos.mjGRID_BOTTOMLEFT,
                        '1 assisted    2 straight    3 coast wave    4 mismatch    5 staged',
                        'P pause    R restart    Q exit',
                    ),
                ]
            )
            window.sync()
            time.sleep(max(0.0, 15 * CONTROL_DT - (time.monotonic() - start)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case', choices=MODES, default='land')
    parser.add_argument('--seconds', type=float, help='Stop after this much simulated time')
    args = parser.parse_args()
    live(args.case, args.seconds)
