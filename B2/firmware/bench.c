// SPDX-License-Identifier: MIT
// B2 bench board, STM32F405RGT6, HSI 16 MHz. Pin assignments: hardware/harness.csv.
// This target has no path from the host payload into an ADC or encoder sample.
#include "b2.h"

#define A 0x40020000u
#define B 0x40020400u
#define C 0x40020800u
#define ADC1 0x40012000u
#define TIM3 0x40000400u
#define TIM4 0x40000800u
#define TIM8 0x40010400u
#define GPIO_IDR(p) REG32((p) + 0x10)
#define GPIO_BSRR(p) REG32((p) + 0x18)
#define MOTOR_DUTY REG32(TIM3 + 0x34)
#define REEL_DUTY REG32(TIM3 + 0x38)
#define SCL 8u
#define SDA 9u
#define IMU 0x6au
#define SHT 0x44u

static void output(uint32_t port, unsigned pin, bool level) {
    GPIO_BSRR(port) = BIT(pin + (level ? 0 : 16));
}
static void pin(uint32_t base, unsigned n, unsigned mode, unsigned af, bool pull) {
    unsigned shift = 2 * n;
    REG32(base + 0x0c) = (REG32(base + 0x0c) & ~(3u << shift)) | ((unsigned)pull << shift);
    if (mode == 2) {
        uint32_t reg = base + 0x20 + 4 * (n / 8);
        unsigned b = 4 * (n % 8);
        REG32(reg) = (REG32(reg) & ~(15u << b)) | (af << b);
    }
    REG32(base) = (REG32(base) & ~(3u << shift)) | (mode << shift);
}
static void pause_us(unsigned us) {
    uint32_t begin = REG32(0xe0001004);
    while ((uint32_t)(REG32(0xe0001004) - begin) < 16 * us) {
    }
}
static bool scl_high(void) {
    output(B, SCL, true);
    uint32_t start = ticks;
    while (!(GPIO_IDR(B) & BIT(SCL)))
        if (ticks - start >= 2) return false;
    pause_us(5);
    return true;
}
static bool start(void) {
    output(B, SDA, true);
    pause_us(5);
    if (!scl_high() || !(GPIO_IDR(B) & BIT(SDA))) return false;
    output(B, SDA, false);
    pause_us(5);
    output(B, SCL, false);
    return true;
}
static void stop(void) {
    output(B, SCL, false);
    output(B, SDA, false);
    pause_us(5);
    scl_high();
    output(B, SDA, true);
    pause_us(5);
}
static int bit(bool value) {
    output(B, SDA, value);
    pause_us(5);
    if (!scl_high()) return -1;
    int result = (GPIO_IDR(B) >> SDA) & 1;
    output(B, SCL, false);
    pause_us(1);
    return result;
}
static bool send(uint8_t byte) {
    for (unsigned i = 0; i < 8; i++, byte <<= 1)
        if (bit(byte & 0x80) < 0) return false;
    return bit(true) == 0;
}
static bool i2c(uint8_t addr, const uint8_t *tx, unsigned n, uint8_t *rx, unsigned count) {
    bool ok = start();
    if (n) {
        ok = ok && send(addr << 1);
        for (unsigned i = 0; i < n && ok; i++)
            ok = send(tx[i]);
        if (count) ok = ok && start();
    }
    if (count) ok = ok && send((addr << 1) | 1);
    for (unsigned i = 0; i < count && ok; i++) {
        uint8_t v = 0;
        for (unsigned j = 0; j < 8; j++) {
            int b = bit(true);
            if (b < 0) {
                ok = false;
                break;
            }
            v = (v << 1) | b;
        }
        rx[i] = v;
        if (ok) ok = bit(i + 1 == count) >= 0;
    }
    stop();
    return ok;
}

static volatile uint8_t co2[12], multiplier;
static volatile uint32_t gas_tick;
void USART2_Handler(void) {
    static uint8_t line[12], n;
    uint32_t sr = REG32(USART2);
    if (!(sr & (BIT(5) | 14))) return;
    uint8_t c = REG32(USART2 + 4);
    if ((sr & 14) || n == sizeof(line)) {
        n = 0;
        return;
    }
    line[n++] = c;
    if (c != '\n') return;
    const uint8_t *p = line + (line[0] == ' ');
    if (n == 9 + (line[0] == ' ') && p[1] == ' ' && p[7] == '\r') {
        if (p[0] == 'Z') {
            for (unsigned i = 0; i < 9; i++)
                co2[i] = p[i];
            gas_tick = ticks;
        } else if (p[0] == '.') {
            unsigned v = 0;
            for (int i = 2; i < 7; i++) {
                if (p[i] < '0' || p[i] > '9') {
                    v = 0;
                    break;
                }
                v = v * 10 + p[i] - '0';
            }
            multiplier = (v == 1 || v == 10 || v == 100) ? v : 0;
        }
    }
    n = 0;
}

static void encoder(uint32_t dev) {
    REG32(dev + 0x2c) = 65535;
    REG32(dev + 0x18) = 0x3131; // input mappings + filters
    REG32(dev + 0x08) = 3;
    REG32(dev + 0x20) = 0x11;
    REG32(dev + 0x14) = 1;
    REG32(dev) = 1;
}
static uint16_t adc(int channel) {
    REG32(ADC1 + 0x34) = channel;
    REG32(ADC1 + 8) |= BIT(30);
    uint32_t t = ticks;
    while (!(REG32(ADC1) & 2))
        if (ticks - t > 1) return 65535;
    return REG32(ADC1 + 0x4c);
}

void board_safe(void) {
    GPIO_BSRR(B) = BIT(1 + 16);
    GPIO_BSRR(C) = BIT(5 + 16) | BIT(8 + 16) | BIT(9 + 16);
    MOTOR_DUTY = REEL_DUTY = 0;
}
void board_init(void) {
    REG32(0xe000edfc) |= BIT(24);
    REG32(0xe0001000) |= 1;
    REG32(RCC + 0x30) |= 7;
    REG32(RCC + 0x40) |= BIT(1) | BIT(2) | BIT(17) | BIT(18);
    REG32(RCC + 0x44) |= BIT(1) | BIT(8);
    (void)REG32(RCC + 0x44);
    board_safe();
    for (int i = 12; i <= 15; i++)
        pin(B, i, 0, 0, true);
    pin(B, 0, 1, 0, false);
    pin(B, 1, 1, 0, false);
    pin(C, 4, 1, 0, false);
    pin(C, 5, 1, 0, false);
    pin(C, 8, 1, 0, false);
    pin(C, 9, 1, 0, false);
    pin(A, 9, 2, 7, false);
    pin(A, 10, 2, 7, true);
    pin(A, 2, 2, 7, false);
    pin(A, 3, 2, 7, true);
    pin(B, 10, 2, 7, false);
    pin(B, 11, 2, 7, true);
    REG32(USART2 + 8) = 417; // 38,400 8N1
    REG32(USART2 + 12) = BIT(13) | BIT(5) | BIT(3) | BIT(2);
    REG32(0xe000e104) = BIT(38 - 32);
    REG32(USART3 + 8) = 139;
    REG32(USART3 + 12) = BIT(13) | BIT(3);
    pin(A, 0, 3, 0, false);
    pin(A, 1, 3, 0, false);
    pin(A, 4, 3, 0, false);
    REG32(ADC1 + 0x10) = 7 | (7 << 3) | (7 << 12);
    REG32(ADC1 + 8) = 1;
    pin(B, 6, 2, 2, true);
    pin(B, 7, 2, 2, true);
    encoder(TIM4);
    pin(C, 6, 2, 3, true);
    pin(C, 7, 2, 3, true);
    encoder(TIM8);
    pin(A, 6, 2, 2, false);
    pin(A, 7, 2, 2, false);
    REG32(TIM3 + 0x2c) = 799;
    REG32(TIM3 + 0x18) = 0x6868;
    REG32(TIM3 + 0x20) = 0x11;
    REG32(TIM3 + 0x14) = 1;
    REG32(TIM3) = 0x81;
    REG32(B + 4) |= BIT(SCL) | BIT(SDA);
    GPIO_BSRR(B) = BIT(SCL) | BIT(SDA);
    pin(B, SCL, 1, 0, false);
    pin(B, SDA, 1, 0, false);
}

void board_sample(Raw *s) {
    static bool imu_ready, sht_pending;
    static uint32_t query, request;
    for (unsigned i = 0; i < sizeof(*s); i++)
        ((volatile uint8_t *)s)[i] = 0;
    uint32_t in = GPIO_IDR(B);
    s->digital = ((in & BIT(12)) ? LEAK : 0) | ((in & BIT(13)) ? AXIS_FAULT : 0) |
                 ((in & BIT(14)) ? ESTOP_OPEN : 0) | ((in & BIT(15)) ? 0 : DRIVER);
    if (s->digital) board_safe();
    s->adc_bus = adc(0);
    s->adc_pull = adc(1);
    s->adc_current = adc(4);
    s->wheel = REG32(TIM4 + 0x24);
    s->reel = REG32(TIM8 + 0x24);
    s->valid = ADC_OK | ENC_OK;
    if (!imu_ready) {
        uint8_t id = 0;
        imu_ready = i2c(IMU, (uint8_t[]){0x0f}, 1, &id, 1) && id == 0x6c &&
                    i2c(IMU, (uint8_t[]){0x12, 0x44}, 2, NULL, 0) &&
                    i2c(IMU, (uint8_t[]){0x11, 0x40}, 2, NULL, 0);
    } else {
        uint8_t xyz[6], sts = 0;
        if (i2c(IMU, (uint8_t[]){0x1e}, 1, &sts, 1) && (sts & 2) &&
            i2c(IMU, (uint8_t[]){0x22}, 1, xyz, 6)) {
            s->gyro_z = (int16_t)(xyz[4] | (xyz[5] << 8));
            s->valid |= IMU_OK;
        } else if (sts == 0xff)
            imu_ready = false;
    }
    if (sht_pending && ticks - request >= 10) {
        if (i2c(SHT, NULL, 0, s->sht, 6)) s->valid |= TH_OK;
        sht_pending = false;
    }
    if (!sht_pending) {
        sht_pending = i2c(SHT, (uint8_t[]){0xfd}, 1, NULL, 0);
        request = ticks;
    }
    if (ticks - query > 200 && (!multiplier || ticks - gas_tick > 150)) {
        uart_write(USART2, multiplier ? 'Z' : '.');
        uart_write(USART2, '\r');
        uart_write(USART2, '\n');
        query = ticks;
    }
    __asm volatile("cpsid i" ::: "memory");
    if (multiplier && gas_tick && ticks - gas_tick < 300) {
        for (int i = 0; i < 12; i++)
            s->gas[i] = co2[i];
        s->valid |= GAS_OK;
        s->gas_scale = multiplier;
    }
    __asm volatile("cpsie i" ::: "memory");
}

void board_drive(const Telemetry *t) {
    static uint16_t seq;
    static bool reverse, wind;
    bool changed = (reverse != (t->pwm < 0)) || (wind != (t->winch < 0));
    if (changed || !(t->flags & ENABLE)) {
        output(B, 1, false);
        output(C, 5, false);
        MOTOR_DUTY = REEL_DUTY = 0;
    }
    reverse = t->pwm < 0;
    wind = t->winch < 0;
    output(B, 0, reverse);
    output(C, 4, wind);
    // One disabled control period on either bridge direction transition.
    if ((t->flags & ENABLE) && !changed) {
        MOTOR_DUTY = (unsigned)(reverse ? -t->pwm : t->pwm) * 800 / 1000;
        REEL_DUTY = (unsigned)(wind ? -t->winch : t->winch) * 720 / 300;
        output(B, 1, t->pwm != 0);
        output(C, 5, t->winch != 0);
    }
    if (t->flags & BRAKE) output(B, 1, true); // PH/EN bridge: EN low and nSLEEP high
    output(C, 8, t->flags & VALVES);
    output(C, 9, t->flags & PUMP);
    // Logical target stream for an external joint gateway, not vendor CAN frames.
    send_frame(USART3, 0x31, ++seq, t, sizeof(*t));
}
