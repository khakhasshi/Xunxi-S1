// SPDX-License-Identifier: MIT
// STM32F405: SysTick supervises the command lease independently of serial input.
#include "b2.h"

#ifdef S1_SIL
#define CLOCK_HZ 168000000u // Fixed SYSCLK of netduinoplus2 in QEMU
#ifdef S1_VECTOR_SIL
#define RX_ID 0x14
#elif defined(S1_ARRAY_SIL)
#define RX_ID 0x12
extern void array_step(const Command *, const Raw *, uint32_t);
#else
#define RX_ID 0x10
#endif
#ifdef S1_VECTOR_SIL
#define RX_LEN (sizeof(Command) + sizeof(Raw) + sizeof(VectorSet))
#else
#define RX_LEN (sizeof(Command) + sizeof(Raw))
#endif
#else
#define CLOCK_HZ 16000000u // STM32 reset clock: internal HSI, no PLL
#define RX_ID 0x11
#define RX_LEN sizeof(Command)
#endif

extern uint32_t _stack, _bss, _ebss, _data, _edata, _ldata;
void Reset_Handler(void);
static void SysTick_Handler(void);
static void USART1_Handler(void);
static void fail(void);
#ifndef S1_SIL
extern void USART2_Handler(void);
#endif
__attribute__((section(".vectors"))) const uintptr_t vectors[16 + 96] = {
    [0] = (uintptr_t)&_stack,
    [1] = (uintptr_t)Reset_Handler,
    [2 ... 14] = (uintptr_t)fail,
    [15] = (uintptr_t)SysTick_Handler,
    [16 + 37] = (uintptr_t)USART1_Handler,
#ifndef S1_SIL
    [16 + 38] = (uintptr_t)USART2_Handler,
#endif
};
volatile uint32_t ticks;
static volatile uint32_t last_good;
static volatile uint8_t rx[256], head, tail;
static volatile bool monitoring, link_lost, overrun;

static void fail(void) {
    board_safe();
    while (true)
        __asm volatile("wfi");
}
static void SysTick_Handler(void) {
    ticks++;
    if (monitoring && (uint32_t)(ticks - last_good) >= LINK_LIMIT_MS) {
        board_safe();
        monitoring = false;
        link_lost = true;
    }
}
static void USART1_Handler(void) {
    uint32_t sr = REG32(USART1);
    if (sr & (BIT(5) | BIT(3) | BIT(2) | BIT(1))) {
        uint8_t c = REG32(USART1 + 4);
        uint8_t next = head + 1;
        if (next == tail || (sr & 14))
            overrun = true;
        else {
            rx[head] = c;
            head = next;
        }
    }
}
void uart_write(uint32_t dev, uint8_t value) {
    while (!(REG32(dev) & BIT(7))) {
    }
    REG32(dev + 4) = value;
}

static uint16_t crc16(const uint8_t *s, unsigned n) {
    uint16_t v = 0xffff;
    while (n--) {
        v ^= (uint16_t)*s++ << 8;
        for (int b = 0; b < 8; b++)
            v = (uint16_t)((v << 1) ^ ((v & 0x8000) ? 0x1021 : 0));
    }
    return v;
}
void send_frame(uint32_t uart, uint8_t type, uint16_t seq, const void *buf, uint8_t n) {
    uint8_t frame[5 + sizeof(Telemetry)];
    if (n > sizeof(Telemetry)) return;
    frame[0] = 1;
    frame[1] = type;
    frame[2] = seq;
    frame[3] = seq >> 8;
    frame[4] = n;
    for (int i = 0; i < n; i++)
        frame[i + 5] = ((const uint8_t *)buf)[i];
    uint16_t crc = crc16(frame, n + 5);
    uart_write(uart, 'S');
    uart_write(uart, '1');
    for (int i = 0; i < n + 5; i++)
        uart_write(uart, frame[i]);
    uart_write(uart, crc);
    uart_write(uart, crc >> 8);
}

static void run(void) {
    uint16_t seq = 0;
    bool seen = false;
    uint8_t frame[9 + RX_LEN];
    unsigned used = 0;
    uint32_t last_byte = 0;
    uint8_t announce[] = {'B', '2', RX_ID, 1, 20};
    send_frame(USART1, 0x80, 0, announce, sizeof(announce));
#ifdef S1_DOCK_SIL
    // Two independent SIL fixtures, modelling the base address straps and
    // the payload's read-only 1-Wire ROM. Never compiled for the physical bench.
    volatile const uint8_t *base = (volatile const uint8_t *)0x20010000u;
    volatile const uint8_t *rom = (volatile const uint8_t *)0x20010100u;
    uint8_t identity[10] = {1, *base};
    for (unsigned i = 0; i < 8; ++i) identity[i+2] = rom[i];
    send_frame(USART1, 0x81, 0, identity, sizeof(identity));
#endif
    for (;;) {
        if (link_lost || overrun) {
            bool lost = link_lost;
            link_lost = false;
            overrun = false;
            tail = head;
            used = 0;
            trip(lost ? LINK : COMMAND);
            board_safe();
            uint32_t age = ticks - last_good;
            send_frame(USART1, 0xe0, seq, &age, sizeof(age));
        }
        if (tail == head) {
            __asm volatile("wfi");
            continue;
        }
        uint8_t c = rx[tail++];
        uint32_t now = ticks;
        if (used && (uint32_t)(now - last_byte) > 80) {
            used = 0;
            status.bad_frames++;
        }
        last_byte = now;
        if (!used && c != 'S') continue;
        if (used == 1 && c != '1') {
            used = (c == 'S');
            continue;
        }
        frame[used++] = c;
        if (used == 7 && (frame[2] != 1 || frame[3] != RX_ID || frame[6] != RX_LEN)) {
            used = 0;
            status.bad_frames++;
            continue;
        }
        if (used != sizeof(frame)) continue;
        used = 0;
        uint16_t checksum = frame[7 + RX_LEN] | (frame[8 + RX_LEN] << 8);
        if (crc16(frame + 2, 5 + RX_LEN) != checksum) {
            status.bad_frames++;
            continue;
        }
        const Command *cmd = (const Command *)(frame + 7);
        uint16_t next = frame[4] | (frame[5] << 8);
        // A restart can synchronize with an OFF command. Emergency stop is
        // accepted even if its counter is old. Stale motion never renews a lease.
        if (seen && (int16_t)(next - seq) <= 0 && cmd->op != OFF && cmd->op != ESTOP) {
            status.bad_frames++;
            continue;
        }
        uint32_t dt = 20;
#ifdef S1_SIL
        const Raw *input = (const Raw *)(frame + 7 + sizeof(Command));
#else
        uint32_t gap = now - last_good;
        if (seen && gap < 10 && cmd->op != ESTOP && cmd->op != OFF) {
            status.bad_frames++;
            continue;
        }
        if (seen && gap >= 10 && gap < LINK_LIMIT_MS) dt = gap;
        Raw sample;
        board_sample(&sample);
        const Raw *input = &sample;
#endif
        if (link_lost || overrun) continue;
        seen = true;
        seq = next;
        last_good = now;
#if defined(S1_VECTOR_SIL)
        vector_step(cmd, input, (const VectorSet *)(input + 1), dt);
#elif defined(S1_SIL) && defined(S1_ARRAY_SIL)
        array_step(cmd, input, dt);
#else
        control_step(cmd, input, dt);
#endif
        monitoring = status.mode != OFF && status.mode != TRIP;
        if (link_lost || overrun) {
            board_safe();
            continue;
        }
        board_drive(&status);
        send_frame(USART1, RX_ID | 0x80, seq, &status, sizeof(status));
    }
}

void Reset_Handler(void) {
    REG32(0xe000ed88) = 0x00f00000; // CP10/11 floating point
    __asm volatile("dsb\nisb" ::: "memory");
    uint32_t *from = &_ldata;
    for (uint32_t *p = &_data; p < &_edata; p++)
        *p = *from++;
    for (uint32_t *p = &_bss; p < &_ebss; p++)
        *p = 0;
    REG32(0xe000ed08) = 0x08000000;
    REG32(0xe000e014) = CLOCK_HZ / 1000 - 1;
    REG32(0xe000e018) = 0;
    REG32(0xe000e010) = 7;
    REG32(RCC + 0x44) |= BIT(4);
    board_init();
    REG32(USART1 + 8) = 139; // 16 MHz / 115200; the emulated UART ignores BRR
    REG32(USART1 + 12) = BIT(13) | BIT(5) | BIT(3) | BIT(2);
    REG32(0xe000e104) = BIT(37 - 32);
    run();
}
