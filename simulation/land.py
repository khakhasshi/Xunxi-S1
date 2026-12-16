# SPDX-License-Identifier: MIT
"""Torque-controlled, free-floating S1 on a plane. SI internally, no pose animation."""

from dataclasses import asdict, dataclass
from math import atan2, cos, degrees, pi, radians, sin

import mujoco as mj
import numpy as np
from model import (
    ACTIVE_R,
    AXLE_TORQUE,
    CAD,
    DRIVES,
    DT,
    JOINT_TORQUE,
    LINKS,
    PATTERN,
    PITCH,
    POWER,
    SPINE,
    TIRE_MU,
    N,
    load,
)

YAW = np.array([c == 'Y' for c in PATTERN])
PHASE = np.radians(36 * np.arange(YAW.sum()))
OMEGA0 = 220 * 2 * pi / 60 * 18 / 26  # P04, no-load output of the B1 spur train
STALL = 1.8 * 0.0980665 * (26 / 18) * 0.90**2  # slope only; not an allowable torque
CONTROL_DT = 0.002
SAMPLE_DT = 0.01
GRAVITY = 9.81


@dataclass(frozen=True)
class Trial:
    label: str = 'land'
    swing_deg: float = 22.0
    period_s: float = 7.0
    speed_m_s: float = 0.22  # no-load rim-speed command, NOT body velocity
    mu: float = TIRE_MU
    dt: float = DT
    settle_s: float = 1.0
    cycles: int = 4  # includes one ramp cycle
    trim_deg: tuple[float, ...] = (-0.50, -0.45, -0.45, -0.45, -0.23)  # J02, J05, J08, J11, J14
    line_gain: float = 0.32
    phase_deg: float = 0.0
    wheel_ramp: float = 1.0  # time to reach the axle command, in periods
    yaw_spread: float = 0.0  # delay from first to last yaw envelope, in periods

    @property
    def duration(self):
        return self.settle_s + self.cycles * self.period_s

    @property
    def measure_from(self):
        return self.settle_s + self.period_s

    def check(self):
        settings = [
            self.swing_deg,
            self.period_s,
            self.speed_m_s,
            self.mu,
            self.dt,
            self.settle_s,
            self.line_gain,
            self.phase_deg,
            self.wheel_ramp,
            self.yaw_spread,
            *self.trim_deg,
        ]
        if not np.isfinite(settings).all() or not isinstance(self.cycles, int):
            raise ValueError('Trial parameters must be finite, cycles must be an integer')
        if (
            not 0 <= self.swing_deg <= CAD['limits'][0]
            or len(self.trim_deg) != sum(~YAW)
            or max(map(abs, self.trim_deg)) > CAD['limits'][1]
        ):
            raise ValueError('Requested joint amplitude outside CAD travel')
        if self.line_gain < 0:
            raise ValueError('Line gain must be nonnegative')
        if not (0 < self.wheel_ramp <= 1 and 0 <= self.yaw_spread < 1):
            raise ValueError('Use 0 < wheel ramp <= 1 and 0 <= yaw spread < 1')
        if self.period_s <= 0 or self.cycles < 2 or self.mu <= 0 or self.settle_s < 0:
            raise ValueError('Use positive period, friction and at least two full cycles')
        if not 0 < self.dt <= CONTROL_DT or not 0 <= self.speed_m_s <= ACTIVE_R * OMEGA0:
            raise ValueError('Invalid step or rim speed above the no-load limit')
        for span, step in [
            (CONTROL_DT, self.dt),
            (SAMPLE_DT, CONTROL_DT),
            (self.period_s, SAMPLE_DT),
            (self.settle_s, SAMPLE_DT),
        ]:
            if abs(span / step - round(span / step)) > 1e-7:
                raise ValueError(f'{span:g} s must be an integer multiple of {step:g} s')


class Control:
    """PD joints, axle torque from a capped DC motor torque/speed line."""

    def __init__(self, m, cfg):
        self.cfg = cfg
        self.q = m.jnt_qposadr[m.actuator_trnid[:, 0]]
        self.v = m.jnt_dofadr[m.actuator_trnid[:, 0]]
        assert [m.joint(j).name for j in m.actuator_trnid[:, 0]] == SPINE + POWER
        self.kp = np.where(YAW, 48.0, 90.0)
        self.kd = np.where(YAW, 1.25, 1.8)
        self.amp = radians(cfg.swing_deg)
        self.w = 2 * pi / cfg.period_s
        self.onsets = np.linspace(0.0, cfg.yaw_spread, YAW.sum())
        self.trim = np.radians(cfg.trim_deg)
        self.root = m.body(LINKS[0]).id
        self.ends = [m.body(LINKS[i]).id for i in (1, -1)]
        self.filtered = 0.0
        self.steer = 0.0

    def set_torques(self, d):
        elapsed = d.time - self.cfg.settle_s
        x = min(1.0, max(0.0, elapsed / self.cfg.period_s))
        a = 0.5 * (1 - cos(pi * x))
        da = 0.5 * pi / self.cfg.period_s * sin(pi * x)
        target = np.zeros(N)
        rate = np.zeros(N)
        phase = self.w * elapsed + radians(self.cfg.phase_deg) - PHASE
        # The optional travelling envelope changes only the first cycle. The
        # sinusoid keeps its original phase, and all amplitudes reach 1 by T.
        gain, slope = a, da
        if self.cfg.yaw_spread and 0 < x < 1:
            span = 1 - self.cfg.yaw_spread
            u = np.clip((x - self.onsets) / span, 0, 1)
            gain = 0.5 * (1 - np.cos(pi * u))
            slope = 0.5 * pi / (self.cfg.period_s * span) * np.sin(pi * u)
        target[YAW] = gain * self.amp * np.sin(phase)
        rate[YAW] = self.amp * (gain * self.w * np.cos(phase) + slope * np.sin(phase))
        target[~YAW] = a * self.trim
        rate[~YAW] = da * self.trim
        if self.cfg.line_gain > 0 and elapsed > 0:
            # Previous physics frame, not a world constraint. A low-pass chord
            # direction and measured COM offset close a steering loop on y=0.
            delta = d.xpos[self.ends[0]] - d.xpos[self.ends[1]]
            error = atan2(delta[1], delta[0]) + atan2(d.subtree_com[self.root, 1], 0.65)
            self.filtered += CONTROL_DT / (0.80 + CONTROL_DT) * (error - self.filtered)
            limit = min(radians(3), radians(CAD['limits'][0]) - self.amp)
            self.steer = a * min(limit, max(-limit, self.cfg.line_gain * self.filtered))
            target[YAW] += self.steer
        vel = d.qvel[self.v]
        cmd = self.kp * (target - d.qpos[self.q[:N]]) + self.kd * (rate - vel[:N])
        # At 24 V, 30 rpm (pi rad/s) is the WHJ03 peak speed. Taper accelerating
        # torque over the final 20% of this assumed limit; retain braking torque.
        upper = JOINT_TORQUE * np.clip((pi - vel[:N]) / (0.2 * pi), 0, 1)
        lower = -JOINT_TORQUE * np.clip((pi + vel[:N]) / (0.2 * pi), 0, 1)
        d.ctrl[:N] = np.clip(cmd, lower, upper)
        if self.cfg.speed_m_s and a > 0:
            wheel_gain = 0.5 * (1 - cos(pi * min(1.0, x / self.cfg.wheel_ramp)))
            desired = wheel_gain * self.cfg.speed_m_s / ACTIVE_R
            tau = STALL * (desired - vel[N:]) / OMEGA0
            d.ctrl[N:] = np.clip(tau, -AXLE_TORQUE, AXLE_TORQUE)
        else:
            d.ctrl[N:] = 0.0  # coasting, no active brake; keep mechanical joint losses
        return target


class Recorder:
    """Time-aligned 100 Hz snapshots. Contact slip is measured at each patch."""

    def __init__(self, m, ctrl):
        self.ctrl = ctrl
        self.ids = np.array([m.body(n).id for n in LINKS])
        self.floor = m.geom('floor').id
        self.station = np.zeros(m.ngeom, dtype=int)
        for g in range(m.ngeom):
            name = m.geom(g).name
            if name.startswith('tread_'):
                _, seg, _ = name.split('_')
                self.station[g] = int(seg)
        self.active = np.isin(self.station, DRIVES)
        # Conservative segment-width prisms, including the rubber flanks. These
        # are measurement aids only, not extra contact surfaces or guide rails.
        self.lengths = np.array([-CAD['nose']] + [PITCH] * (N - 1) + [CAD['tip']])
        self.jac = np.empty((3, m.nv))
        self.force = np.empty(6)
        self.records = []

    def sample(self, m, d, target, work):
        # Forward recomputes contacts and poses at q(t), never at q(t-dt).
        mj.mj_forward(m, d)
        station_load = np.zeros(N + 1)
        # [longitudinal absolute slip x Fz, lateral absolute slip x Fz, sum Fz]
        slip = np.zeros((2, 3))
        others = 0
        self_hits = 0
        for ci, c in enumerate(d.contact):
            if c.efc_address < 0:
                continue
            if self.floor not in (c.geom1, c.geom2):
                self_hits += 1
                continue
            geom = c.geom2 if c.geom1 == self.floor else c.geom1
            mj.mj_contactForce(m, d, ci, self.force)
            fn = max(0.0, self.force[0])
            st = self.station[geom]
            if not st:
                others += fn
                continue
            station_load[st] += fn
            if fn < 1e-8:
                continue
            mj.mj_jac(m, d, self.jac, None, c.pos, m.geom_bodyid[geom])
            v = self.jac @ d.qvel
            # Local +X is tailward. Only the horizontal components of the
            # longitudinal and lateral speeds are used on the level plane.
            ax, ay = d.xmat[self.ids[st], (0, 3)]
            norm = max(1e-10, (ax**2 + ay**2) ** 0.5)
            j = int(self.active[geom])
            slip[j, 0] += fn * abs(ax * v[0] + ay * v[1]) / norm
            slip[j, 1] += fn * abs(ax * v[1] - ay * v[0]) / norm
            slip[j, 2] += fn
        links = d.xpos[self.ids]
        nose = d.site('nose').xpos.copy()
        tail = d.site('fin').xpos.copy()
        chord = links[1] - links[-1]
        axes = d.xmat[self.ids].reshape(-1, 3, 3)
        y0 = links[:, 1]
        y1 = y0 + self.lengths * axes[:, 1, 0]
        width = 0.042 * abs(axes[:, 1, 1]) + 0.043 * abs(axes[:, 1, 2])
        envelope = [np.min(np.minimum(y0, y1) - width), np.max(np.maximum(y0, y1) + width)]
        self.records.append(
            {
                't': float(d.time),
                'qpos': d.qpos.copy(),
                'qvel': d.qvel.copy(),
                'target': target.copy(),
                'q': d.qpos[self.ctrl.q],
                'qd': d.qvel[self.ctrl.v],
                'steer': self.ctrl.steer,
                'tau': d.actuator_force.copy(),
                'work': work.copy(),
                'com': d.subtree_com[self.ctrl.root].copy(),
                'links': links,
                'nose': nose,
                'tail': tail,
                'heading': atan2(chord[1], chord[0]),
                'envelope': envelope,
                'head_yaw': atan2(-axes[0, 1, 0], -axes[0, 0, 0]),
                'head_pitch': np.arcsin(-axes[0, 2, 0]),
                'roll': np.arctan2(axes[:, 2, 1], axes[:, 2, 2]),
                'min_up': float(d.xmat[self.ids, 8].min()),
                'slip': slip,
                'loads': station_load,
                'skid_load': others,
                'contacts': d.ncon,
                'self_hits': self_hits,
                'penetration': max(0.0, -d.contact.dist.min()) if d.ncon else 0.0,
            }
        )

    def arrays(self):
        data = {k: np.array([row[k] for row in self.records]) for k in self.records[0]}
        # Shared display signals in CSV, plots and video. The summary instead
        # uses the net displacement between the observation endpoints.
        x, t = data['com'][:, 0], data['t']
        j = np.maximum(0, np.arange(len(t)) - round(0.2 / SAMPLE_DT))
        data['forward_m'] = x - x[0]
        data['vx_200ms'] = np.divide(x - x[j], t - t[j], out=np.zeros_like(t), where=t > t[j])
        return data


def metrics(cfg, data, mass):
    first = round(cfg.measure_from / SAMPLE_DT)
    s = slice(first, -1)
    t = data['t']
    seconds = t[-1] - t[first]
    xy = data['com'][:, :2]
    dx, dy = xy[-1] - xy[first]
    err = data['q'][s, :N] - data['target'][s]
    torques = data['tau'][s]
    load = data['loads'][s, 1:-1]
    reaction = load.sum(axis=1) + data['skid_load'][s]
    envelope = data['envelope'][s]
    slip = data['slip'][s].sum(axis=0)
    work = data['work'][-1] - data['work'][first]
    return dict(
        **asdict(cfg),
        duration_s=cfg.duration,
        from_s=cfg.measure_from,
        steady_s=seconds,
        mass_kg=mass,
        x_total_m=xy[-1, 0] - xy[0, 0],
        dx_m=dx,
        dy_m=dy,
        initial_window_y_m=xy[first, 1],
        end_y_m=xy[-1, 1],
        vx_m_s=dx / seconds,
        vy_m_s=dy / seconds,
        course_deg=degrees(atan2(dy, dx)) if np.hypot(dx, dy) > 0.005 else None,
        com_y_pp_m=np.ptp(xy[s, 1]),
        max_offset_m=np.abs(xy[s, 1]).max(),
        nose_y_pp_m=np.ptp(data['nose'][s, 1]),
        heading_range_deg=degrees(np.ptp(np.unwrap(data['heading'][s]))),
        max_roll_deg=degrees(np.max(abs(data['roll'][s]))),
        head_yaw_pp_deg=degrees(np.ptp(np.unwrap(data['head_yaw'][s]))),
        max_width_m=np.ptp(envelope, axis=1).max(),
        corridor_m=envelope[:, 1].max() - envelope[:, 0].min(),
        envelope_min_y_m=envelope[:, 0].min(),
        envelope_max_y_m=envelope[:, 1].max(),
        yaw_rms_deg=degrees(np.sqrt(np.mean(err[:, YAW] ** 2))),
        pitch_rms_deg=degrees(np.sqrt(np.mean(err[:, ~YAW] ** 2))),
        max_joint_nm=np.max(abs(torques[:, :N])),
        max_drive_nm=np.max(abs(torques[:, N:])),
        yaw_limit_pct=100 * np.mean(abs(torques[:, :N][:, YAW]) >= JOINT_TORQUE - 0.0001),
        drive_limit_pct=100 * np.mean(abs(torques[:, N:]) >= AXLE_TORQUE - 0.0001),
        max_joint_speed_rad_s=np.max(abs(data['qd'][s, :N])),
        mean_driven_rpm=np.mean(data['qd'][s, N:]) * 30 / pi,
        positive_work_j=work.sum(),
        joint_work_j=work[:N].sum(),
        drive_work_j=work[N:].sum(),
        positive_w=work.sum() / seconds,
        positive_j_per_m=work.sum() / dx if dx > 0.005 else None,
        drive_slip_m_s=slip[1, 0] / max(slip[1, 2], 1e-12),
        tire_lateral_slip_m_s=slip[:, 1].sum() / max(slip[:, 2].sum(), 1e-12),
        mean_loaded_axles=np.mean((load > 0.1).sum(axis=1)),
        **{f'B{i:02d}_load_n': np.mean(load[:, i - 1]) for i in DRIVES},
        **{f'B{i:02d}_contact_pct': 100 * np.mean(load[:, i - 1] > 0.1) for i in DRIVES},
        driven_load_pct=100 * slip[1, 2] / reaction.sum(),
        skid_load_pct=100 * data['skid_load'][s].sum() / reaction.sum(),
        mean_support_n=reaction.mean(),
        support_std_n=reaction.std(),
        weight_n=GRAVITY * mass,
        min_up=data['min_up'].min(),
        max_penetration_mm=data['penetration'].max() * 1000,
        max_self_contacts=int(np.max(data['self_hits'])),
    )


def run(cfg, *, visuals=False):
    """Start from the XML default state. Only actuator controls are written."""
    cfg.check()
    m = load(dt=cfg.dt, mu=cfg.mu, visuals=visuals)
    d = mj.MjData(m)
    ctrl = Control(m, cfg)
    log = Recorder(m, ctrl)
    ticks = round(cfg.duration / CONTROL_DT)
    sample_ticks = round(SAMPLE_DT / CONTROL_DT)
    nsub = round(CONTROL_DT / cfg.dt)
    work = np.zeros(m.nu)
    start, stop = round(cfg.settle_s / CONTROL_DT), round(cfg.measure_from / CONTROL_DT)
    # Each motor is direct, scalar and has unit gear. Its clipped command is
    # held for a full control interval, so cap times can be counted at 500 Hz.
    startup = np.empty((stop - start, m.nu))
    for i in range(ticks + 1):
        target = ctrl.set_torques(d)
        if start <= i < stop:
            startup[i - start] = np.abs(d.ctrl)
        if i % sample_ticks == 0:
            log.sample(m, d, target, work)
        if i == ticks:
            break
        before = d.qpos[ctrl.q]
        mj.mj_step(m, d, nstep=nsub)
        # Motor force is held constant over a control tick; scalar hinge
        # positions are unwrapped. Report positive work, not battery energy.
        work += np.maximum(0.0, d.ctrl * (d.qpos[ctrl.q] - before))
    if d.warning.number.any() or abs(d.time - cfg.duration) > 1e-7 or not np.isfinite(d.qpos).all():
        raise RuntimeError((cfg.label, d.time, d.warning.number.tolist()))
    arr = log.arrays()
    summary = metrics(cfg, arr, m.body_mass.sum())
    spine = startup[:, :N].max(axis=1)
    axles = startup[:, N:].max(axis=1)
    summary['startup_peak_joint_nm'] = spine.max()
    summary['startup_peak_drive_nm'] = axles.max()
    summary['startup_joint_capped_s'] = np.count_nonzero(spine >= JOINT_TORQUE - 1e-9) * CONTROL_DT
    summary['startup_drive_capped_s'] = np.count_nonzero(axles >= AXLE_TORQUE - 1e-9) * CONTROL_DT
    summary['solver_warnings'] = int(d.warning.number.sum())
    return summary, arr
