# SPDX-License-Identifier: MIT
"""Couple an actual Cortex-M firmware process to the 45-DoF free-base S1.

Physics and the virtual instruments live here. Only the raw transducer frame
crosses the boundary into the controller; truth is kept for post-run grading.
"""

import math
import sys

import mujoco as mj
import numpy as np
from power import SPEC, Tether
from tools import HERE
from wire import Mode, sample

sys.path.insert(0, str(HERE.parent / 'simulation'))
from land import OMEGA0, STALL, YAW
from model import AXLE_TORQUE, JOINT_TORQUE, N, load

PERIOD = 0.020
SERVO = 0.002


class Snake:
    def __init__(self, model=None):
        self.m = m = load() if model is None else model
        self.d = d = mj.MjData(m)
        self.q = m.jnt_qposadr[m.actuator_trnid[:, 0]]
        self.v = m.jnt_dofadr[m.actuator_trnid[:, 0]]
        self.tether = Tether()
        self.kp = np.where(YAW, 48.0, 90.0)
        self.kd = np.where(YAW, 1.25, 1.8)
        self.body = m.body('B02').id
        self.b02 = m.body('B02_axle').id
        self.tail = m.body('T15').id
        self.eye = m.body('H00').id
        self.prev = np.zeros(N)
        self.velocity = np.zeros(6)
        self.ft = np.zeros(3)
        self.moment = np.zeros(3)
        self.gyro = 0.22
        self.clock = 0
        self.co2 = 448.0
        self.target = np.array([3.5, 0.28])
        # Start the instruments after settling. The paid-out counter is zeroed
        # at this datum, with 0.4 m already between the tail and the fairlead.
        mj.mj_step(m, d, nstep=400)
        mj.mj_forward(m, d)
        self.origin = d.xpos[self.b02, :2].copy()
        self.fairlead = d.site('fin').xpos[:2].copy() - np.array([0.4, 0.0])
        self.last_length = 0.4
        self.alarms = set()

    def raw(self):
        errors = self.alarms
        digital = sum(
            mask for name, mask in [('leak', 1), ('driver', 2), ('stop', 4), ('axis', 8)] if name in errors
        )
        wire = self.tether
        return sample(
            bus=18.8 if 'sag' in errors else wire.bus,
            current=2.65 if 'overcurrent' in errors else wire.amps,
            pull=7.2 if 'pull' in errors else wire.tension,
            wheel=self.d.qpos[self.q[N]] * 1024 / (2 * math.pi),
            reel=wire.paid * wire.counts_per_m,
            gyro_dps=self.gyro,
            temp=23.5 + 0.9 * math.sin(0.076 * self.clock),
            humidity=61 + 3 * math.sin(0.086 * self.clock),
            valid=29 if 'imu' in errors else 31,
            digital=digital,
            ppm=self.co2,
            gas=b' Z 0xx12\r\n' if 'gas' in errors else None,
            bad_crc='sht' in errors,
        )

    def advance(self, t, *, inspect_step=None):
        m, d = self.m, self.d
        enabled = bool(t['flags'] & 1)
        powered = t['mode'] not in (Mode.OFF, Mode.TRIP)
        target = np.radians(np.array(t['joints']) * 0.001)
        # The external joint gateway interpolates references; each motor is
        # torque limited. Its local joint feedback is not a world-space pose.
        derivative = (target - self.prev) / PERIOD
        samples = round(PERIOD / SERVO)
        # Instrument every servo update, including short peaks between UART frames.
        self.servo_peak_nm = self.servo_cap_s = 0.0
        angular = 0.0
        duty = np.asarray(t['wheel_pwm'],dtype=float)*.001 if 'wheel_pwm' in t else t['pwm']*.001
        mean_duty = float(np.mean(abs(duty))) if 'wheel_pwm' in t else abs(duty)
        for i in range(samples):
            vel = d.qvel[self.v]
            ref = self.prev + (target - self.prev) * (i + 1) / samples
            tau = self.kp * (ref - d.qpos[self.q[:N]]) + self.kd * (derivative - vel[:N])
            d.ctrl[:N] = np.clip(tau, -JOINT_TORQUE, JOINT_TORQUE) if powered else 0.0
            peak = float(np.max(np.abs(d.ctrl[:N])))
            self.servo_peak_nm = max(self.servo_peak_nm, peak)
            if peak >= JOINT_TORQUE:
                self.servo_cap_s += SERVO
            d.ctrl[N:] = (
                np.clip(STALL * (duty - vel[N:] / OMEGA0), -AXLE_TORQUE, AXLE_TORQUE)
                if enabled or t['flags'] & 64
                else 0.0
            )
            # Explicit bench input-current assumption. No battery-runtime inference.
            amps = 0.32 + 0.22 * mean_duty + 0.10 * abs(t['winch']) / 300 + 0.12 * bool(t['flags'] & 4)
            amps += 0.24 * np.mean(abs(d.ctrl[:N])) + 0.40 * np.mean(abs(d.ctrl[N:])) / AXLE_TORQUE
            tail = d.site('fin').xpos
            length, tangent = self.tether_span(tail[:2])
            rate = (length - self.last_length) / SERVO
            self.last_length = length
            self.tether.step(length - 0.4, rate, t['winch'], amps, SERVO, jam='jam' in self.alarms)
            d.qfrc_applied.fill(0)
            self.ft[:2] = -self.tether.tension * tangent
            mj.mj_applyFT(m, d, self.ft, self.moment, tail, self.tail, d.qfrc_applied)
            substeps = round(SERVO / m.opt.timestep)
            if inspect_step is None:
                mj.mj_step(m, d, nstep=substeps)
            else:
                for _ in range(substeps):
                    mj.mj_step(m, d)
                    inspect_step(d)
            # mj_objectVelocity(local=1) would refer to the principal inertia
            # frame. Project world angular rate onto the IMU's actual body Z.
            mj.mj_objectVelocity(m, d, mj.mjtObj.mjOBJ_BODY, self.body, self.velocity, 0)
            angular += self.velocity[:3] @ d.xmat[self.body, 2::3]
        if d.warning.number.any():
            raise ArithmeticError(d.warning.number.tolist())
        self.prev = target
        self.clock += PERIOD
        self.gyro = math.degrees(angular / samples) + 0.22 + 0.03 * math.sin(self.clock * 16)
        self.co2 += ((970 if t['flags'] & 4 else 448) - self.co2) * (1 - math.exp(-PERIOD / 1.6))

    def truth(self):
        return self.d.xpos[self.b02, :2] - self.origin

    def tether_span(self, tail_xy):
        vec = tail_xy - self.fairlead
        length = max(1e-6, math.hypot(*vec))
        return length, vec / length

    def vision(self):
        # A synthetic thermal reference in a test lane. Only angular image
        # information is exposed. The surveyed point stays in the grader.
        p = self.d.site('nose').xpos[:2] - self.origin
        v = self.target - p
        forward = -self.d.xmat[self.eye, [0, 3]]
        direction = math.atan2(forward[0] * v[1] - forward[1] * v[0], np.dot(v, forward))
        return direction, math.hypot(*v)

    def state(self):
        w = self.tether
        return {
            'radius_mm': round(1000 * w.radius, 2),
            'drum_rpm': round(w.drum_rpm, 1),
            'drum_nm': round(w.torque, 3),
            'line_loss': round(w.loss, 3),
            'limit_m': SPEC['fixed_length_m'],
        }
