// SPDX-License-Identifier: MIT
// One 50 Hz controller shared by the STM32F405 bench and its QEMU target.
#include "b2.h"

Telemetry status;
static bool armed, have_counts;
static uint16_t last_wheel, last_reel;
static float px, py, yaw, cable, bias, sigma, speed_ref, integral, wave_s, steer_deg;
static uint32_t sample_ms, still_ms, stuck_reel_ms, stuck_wheel_ms;
static uint8_t previous_gait;
static const float pi = 3.14159265359f;

static float clip(float x, float low, float high) {
    return x < low ? low : (x > high ? high : x);
}
static int32_t nearest(float v) {
    return (int32_t)(v + (v < 0 ? -.5f : .5f));
}
static float wrap(float a) {
    while (a > pi)
        a -= 2 * pi;
    while (a < -pi)
        a += 2 * pi;
    return a;
}
static float sine(float a) {
    a = wrap(a);
    if (a > pi * .5f) a = pi - a;
    if (a < -pi * .5f) a = -pi - a;
    float x = a * a;
    return a * (1 + x * (-.16666667f + x * (.008333333f + x * (-.0001984127f + x * .00000275573f))));
}
static float ramp(float u) {
    return .5f * (1 - sine(pi * (clip(u, 0, 1) + .5f)));
}
static uint16_t adc_mv(uint16_t raw) {
    return (uint16_t)((raw * 3300u + 2047) / 4095);
}

static uint8_t crc8(const uint8_t *b) {
    uint8_t value = 0xff;
    for (int i = 0; i < 2; i++) {
        value ^= b[i];
        for (int j = 0; j < 8; j++)
            value = (uint8_t)((value << 1) ^ ((value & 128) ? 0x31 : 0));
    }
    return value;
}

static uint16_t sprint(const uint8_t *line, uint8_t scale) {
    // Filtered Z field, five digits, optional leading space. Never guess scale.
    if (scale != 1 && scale != 10 && scale != 100) return 0xffff;
    if (*line == ' ') line++;
    if (line[0] != 'Z' || line[1] != ' ' || line[7] != '\r' || line[8] != '\n') return 0xffff;
    unsigned value = 0;
    for (int i = 2; i <= 6; i++) {
        if (line[i] < '0' || line[i] > '9') return 0xffff;
        value = value * 10 + line[i] - '0';
    }
    return value * scale <= 50000 ? value * scale : 0xffff;
}

static unsigned acquire(const Raw *s, uint32_t dt_ms) {
    Telemetry *t = &status;
    unsigned fault = 0;
    t->valid = s->valid & 31;
    t->digital = s->digital;
    if (s->adc_bus > 4095 || s->adc_current >= 4095 || s->adc_pull > 4095) t->valid &= ~ADC_OK;
    t->bus_mv = adc_mv(s->adc_bus) * 11;    // 100k / 10k, Vref=3.3 V
    t->current_ma = adc_mv(s->adc_current); // external 1 V/A conditioner
    int mv = adc_mv(s->adc_pull);           // external 0.2 V + 0.1 V/N
    if (mv < 150 || mv > 2900) t->valid &= ~ADC_OK;
    t->pull_cn = mv > 200 ? mv - 200 : 0;
    if (t->bus_mv < 20500 || t->bus_mv > 27700) fault |= VOLTAGE;
    if (t->current_ma >= 2300) fault |= CURRENT;
    if (t->pull_cn >= 600) fault |= TENSION;
    if (s->digital & LEAK) fault |= WET;
    if (s->digital & ESTOP_OPEN) fault |= STOP;
    if (s->digital & (DRIVER | AXIS_FAULT)) fault |= MOTOR;
    t->ppm = sprint(s->gas, s->gas_scale);
    if (t->ppm == 0xffff) t->valid &= ~GAS_OK;
    if (crc8(s->sht) != s->sht[2] || crc8(s->sht + 3) != s->sht[5]) t->valid &= ~TH_OK;
    t->temperature_centi = -4500 + ((s->sht[0] * 256u + s->sht[1]) * 17500u + 32767u) / 65535u;
    int rh = -600 + (int)(((s->sht[3] * 256u + s->sht[4]) * 12500u + 32767u) / 65535u);
    t->rh_centi = rh < 0 ? 0 : rh > 10000 ? 10000 : rh;

    // Signed differences handle wrap of both 16-bit quadrature counters.
    int dw = have_counts ? (int16_t)(s->wheel - last_wheel) : 0;
    int dr = have_counts ? (int16_t)(s->reel - last_reel) : 0;
    // A jam may settle below the hard tension threshold because speed is
    // derated. Supervise commanded direction against independent encoders.
    bool jammed = (t->winch > 40 && dr <= 1) || (t->winch < -40 && dr >= -1 && cable > 10);
    bool no_roll = (t->pwm > 500 && dw <= 1) || (t->pwm < -500 && dw >= -1);
    stuck_reel_ms = jammed ? stuck_reel_ms + dt_ms : 0;
    stuck_wheel_ms = no_roll ? stuck_wheel_ms + dt_ms : 0;
    if (stuck_reel_ms >= 260) fault |= REEL_JAM;
    if (stuck_wheel_ms >= 500) fault |= NO_ROLL;
    last_wheel = s->wheel;
    last_reel = s->reel;
    if (dw > (int)dt_ms * 6 || dw < -(int)dt_ms * 6 || dr > (int)dt_ms * 6 || dr < -(int)dt_ms * 6)
        t->valid &= ~ENC_OK;
    have_counts = (t->valid & ENC_OK) != 0;
    if ((t->valid & 7) != 7) {
        t->speed = 0;
        sigma += 2;
        return fault | SENSOR;
    }
    float ds = dw * (32 * pi / 1024), dt = dt_ms * .001f;
    cable = clip(cable + dr * (40 * pi / 1024), 0, 100000);
    float omega = s->gyro_z * .00875f; // LSM6DSOX, 250 dps
    if (!armed && dw == 0 && omega > -1.5f && omega < 1.5f) bias += .10f * (omega - bias);
    float delta = (omega - bias) * (pi / 180) * dt;
    px += ds * sine(yaw + .5f * delta + .5f * pi);
    py += ds * sine(yaw + .5f * delta);
    yaw = wrap(yaw + delta);
    // Engineering uncertainty allowance, not statistical covariance.
    sigma += .035f * (ds < 0 ? -ds : ds) + .15f * dt + 2 * (delta < 0 ? -delta : delta);
    t->uncertainty_mm = nearest(clip(sigma + 10, 10, 65535));
    t->speed = nearest(ds / dt);
    t->payout_mm = nearest(cable);
    t->x_mm = nearest(px);
    t->y_mm = nearest(py);
    t->yaw_mdeg = nearest(yaw * 180000 / pi);
    return fault;
}

static void neutral(void) {
#ifdef S1_VECTOR_SIL
    for (unsigned i=0;i<4;i++) status.wheels[i]=0;
#endif
    status.flags = 0;
    status.demand = 0;
    status.pwm = 0;
    status.winch = 0;
    speed_ref = 0;
    integral = 0;
    wave_s = 0;
    sample_ms = 0;
    steer_deg = 0;
    stuck_reel_ms = 0;
    stuck_wheel_ms = 0;
    still_ms = 0;
    for (unsigned i = 0; i < 15; i++)
        status.joints[i] = 0;
}
void trip(uint16_t cause) {
    armed = false;
    status.faults |= cause;
    status.mode = TRIP;
    neutral();
}

static void joint_reference(float dt, float steer, bool wave) {
    // 10 yaw / 5 pitch, head to tail. Delayed envelopes as in the S1 staged trial.
    const int trim[] = {-500, -450, -450, -450, -230};
    steer_deg += clip(steer - steer_deg, -7 * dt, 7 * dt);
    if (wave)
        wave_s += dt;
    else
        wave_s = 0;
    if (wave_s >= 14) wave_s -= 7;
    unsigned k = 0;
    for (unsigned j = 0; j < 15; j++) {
        int target;
        if (j % 3 == 1)
            target = trim[j / 3];
        else {
            float gain = ramp((wave_s - 1.75f * k / 9) / 5.25f);
            float q = steer_deg + 22 * gain * sine(2 * pi * wave_s / 7 - k * pi / 5);
            target = nearest(1000 * clip(q, -25, 25));
            k++;
        }
        int old = status.joints[j];
        status.joints[j] = old + nearest(clip(target - old, -45000 * dt, 45000 * dt));
    }
}

void control_step(const Command *c, const Raw *s, uint32_t dt_ms) {
    Telemetry *t = &status;
    t->ms += dt_ms;
    unsigned fault = acquire(s, dt_ms);
    bool zero = c->speed_mm_s == 0 && c->steer_mdeg == 0;
    if (c->op == ESTOP) fault |= STOP;
    if (c->op > ESTOP || c->op == TRIP || c->gait > 1 || c->speed_mm_s > 220 || c->speed_mm_s < -140 ||
        c->steer_mdeg > 3000 || c->steer_mdeg < -3000 || (c->op != DRIVE && !zero))
        fault |= COMMAND;
    if (c->op == SAMPLE && !(t->valid & GAS_OK)) fault |= SENSOR;
    if (t->payout_mm >= 9800 && c->op == DRIVE && c->speed_mm_s > 0) fault |= LIMIT;
    if (fault) {
        trip(fault);
        return;
    }
    if (c->op == CLEAR) {
        armed = false;
        if (zero && t->pull_cn < 250 && t->bus_mv >= 21500) t->faults = 0;
    }
    if (t->faults) {
        trip(0);
        return;
    }
    if (c->op == OFF) armed = false;
    if (c->op == ARM && zero) armed = true;
    if (!armed) {
        t->mode = OFF;
        neutral();
        return;
    }
    if (c->op != t->mode || previous_gait != c->gait) {
        sample_ms = 0;
        wave_s = 0;
        integral = 0;
    }
    previous_gait = c->gait;
    t->mode = c->op;
    t->flags = 0;
    still_ms = (t->speed > -10 && t->speed < 10) ? still_ms + dt_ms : 0;
    if (c->op != DRIVE && c->op != RECOVER) {
        t->demand = 0;
        t->pwm = 0;
        t->winch = 0;
        speed_ref = 0;
        integral = 0;
        t->flags = BRAKE;
        if (still_ms >= 180 && c->op == SAMPLE) {
            sample_ms += dt_ms;
            t->flags |= VALVES;
            if (sample_ms >= 150) t->flags |= PUMP;
        } else
            sample_ms = 0;
        if (c->op == LISTEN && still_ms >= 200) t->flags |= QUIET;
        return;
    }
    bool recovery = c->op == RECOVER;
    if (recovery && cable <= 5) {
        neutral();
        t->flags = AT_HOME | BRAKE;
        return;
    }
    float dt = dt_ms * .001f;
    float goal = recovery ? -80 : c->speed_mm_s;
    if (t->pull_cn > 350) {
        goal *= clip((600 - t->pull_cn) / 250.f, 0, 1);
        t->flags |= DERATE;
    }
    speed_ref += clip(goal - speed_ref, -200 * dt, 200 * dt);
    if (goal == 0) {
        speed_ref = 0;
        integral = 0;
    }
    bool wave = c->gait && !recovery && goal > 0;
    joint_reference(dt, recovery ? 0 : c->steer_mdeg * .001f, wave);
    float error = speed_ref - t->speed;
    integral = clip(integral + error * dt * 1.9f, -100, 100);
    t->demand = nearest(speed_ref);
    float u = 3.92f * speed_ref + 1.10f * error + integral;
    t->pwm = nearest(speed_ref > 0 ? clip(u, 0, 940) : (speed_ref < 0 ? clip(u, -940, 0) : 0));
    float trim = .6f * (t->pull_cn - 100);
    t->winch = nearest(speed_ref > 0 ? clip(speed_ref + trim, 0, 300)
                                     : (speed_ref < 0 ? clip(speed_ref + trim, -160, 0) : 0));
    if (speed_ref != 0) t->flags |= ENABLE;
}
