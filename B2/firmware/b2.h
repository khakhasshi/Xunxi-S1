// SPDX-License-Identifier: MIT
#ifndef S1_B2_H
#define S1_B2_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define REG32(addr) (*(volatile uint32_t *)(uintptr_t)(addr))
#define BIT(n) (1u << (n))
#define PACKED __attribute__((packed))
#define LINK_LIMIT_MS 250u
#define USART1 0x40011000u
#define USART2 0x40004400u
#define USART3 0x40004800u
#define RCC 0x40023800u

enum Op { OFF, ARM, DRIVE, SAMPLE, LISTEN, RECOVER, TRIP, CLEAR, ESTOP };
enum Trip {
    LINK = BIT(0),
    STOP = BIT(1),
    VOLTAGE = BIT(2),
    CURRENT = BIT(3),
    WET = BIT(4),
    TENSION = BIT(5),
    MOTOR = BIT(6),
    SENSOR = BIT(7),
    COMMAND = BIT(8),
    LIMIT = BIT(9),
    REEL_JAM = BIT(10),
    NO_ROLL = BIT(11)
};
enum Signal { ADC_OK = 1, IMU_OK = 2, ENC_OK = 4, TH_OK = 8, GAS_OK = 16 };
enum Digital { LEAK = 1, DRIVER = 2, ESTOP_OPEN = 4, AXIS_FAULT = 8 };
enum Output { ENABLE = 1, VALVES = 2, PUMP = 4, QUIET = 8, DERATE = 16, AT_HOME = 32, BRAKE = 64 };

typedef struct PACKED {
    uint8_t op, gait;
    int16_t speed_mm_s, steer_mdeg;
} Command;

// A bench sample has no absolute position, true heading or target coordinates.
typedef struct PACKED {
    uint16_t adc_bus, adc_current, adc_pull, wheel, reel;
    int16_t gyro_z;
    uint8_t digital, valid, sht[6], gas[12], gas_scale;
} Raw;

typedef struct PACKED {
    uint32_t ms;
    uint16_t faults;
    uint8_t mode, flags;
    uint16_t bus_mv, current_ma, pull_cn, ppm;
    int16_t temperature_centi;
    uint16_t rh_centi;
    int16_t demand, speed, pwm, winch;
    int32_t payout_mm, x_mm, y_mm, yaw_mdeg;
    uint16_t uncertainty_mm, bad_frames;
    uint8_t valid, digital;
    int16_t joints[15];
#ifdef S1_VECTOR_SIL
    int16_t wheels[4];
#endif
} Telemetry;

#ifdef S1_VECTOR_SIL
#ifndef S1_SIL
#error "Vector actuation is a simulation-only protocol"
#endif
typedef struct PACKED { int16_t joints[15], wheels[4], winch; } VectorSet;
void vector_step(const Command *, const Raw *, const VectorSet *, uint32_t);
_Static_assert(sizeof(VectorSet)==40 && sizeof(Telemetry)==88, "Vector wire format");
#else
_Static_assert(sizeof(Raw) == 33 && sizeof(Command) == 6 && sizeof(Telemetry) == 80, "B2 wire format");
#endif
extern volatile uint32_t ticks;
extern Telemetry status;
void control_step(const Command *cmd, const Raw *raw, uint32_t dt_ms);
void trip(uint16_t cause);
void uart_write(uint32_t device, uint8_t byte);
void board_init(void);
void board_safe(void);
void board_sample(Raw *raw);
void board_drive(const Telemetry *t);
void send_frame(uint32_t uart, uint8_t type, uint16_t seq, const void *buf, uint8_t count);
#endif
