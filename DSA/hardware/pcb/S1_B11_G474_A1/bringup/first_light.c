// SPDX-License-Identifier: MIT
// STM32G474RET6, reset HSI16. Read-only bench image: no pump, heater or CAN commands.
#include <stdint.h>
#define REG(base, offset) (*(volatile uint32_t *)((base) + (offset)))
#define RCC 0x40021000u
#define GPIOA 0x48000000u
#define USART2 0x40004400u
#define ADC1 0x50000000u
#define ADC12_COMMON 0x50000300u

void reset_handler(void);
static void fault(void) { for (;;) {} }
__attribute__((section(".vectors"), used))
const uintptr_t vectors[] = {0x20004000, (uintptr_t)reset_handler, (uintptr_t)fault, (uintptr_t)fault};

static void delay(unsigned loops) {
    for (volatile unsigned i = 0; i < loops; ++i) {}
}
static void send(char c) {
    while (!(REG(USART2, 0x1c) & (1u << 7))) {}
    REG(USART2, 0x28) = (unsigned char)c;
}
static void text(const char *s) { while (*s) send(*s++); }
static void number(unsigned value) {
    char digits[4];
    unsigned count = 0;
    do {
        digits[count++] = '0' + value % 10;
        value /= 10;
    } while (value);
    while (count) send(digits[--count]);
}
void reset_handler(void) {
    REG(RCC, 0x4c) |= (1u << 13) | 5u; // ADC12, GPIOC, GPIOA
    REG(RCC, 0x58) |= 1u << 17;       // USART2
    (void)REG(RCC, 0x58);
    REG(GPIOA, 0x20) = (REG(GPIOA, 0x20) & ~(15u << 8)) | (7u << 8);
    REG(GPIOA, 0x00) = (REG(GPIOA, 0x00) & ~(3u << 4)) | (2u << 4); // PA2 AF7
    REG(USART2, 0x0c) = 139; // 16 MHz / 115200, oversampling by 16
    REG(USART2, 0x00) = 9;   // UE | TE
    text("B11,G474,ADC12_RAW,XP,XM,YP,YM\r\n");
    REG(ADC12_COMMON, 0x08) = 3u << 16; // synchronous HCLK/4 = 4 MHz
    REG(ADC1, 0x08) = 1u << 28;         // leave deep power-down, enable regulator
    delay(2000);
    REG(ADC1, 0x08) |= 1u << 31;        // single-ended calibration
    while (REG(ADC1, 0x08) & (1u << 31)) {}
    delay(100);
    REG(ADC1, 0x14) = (7u << 18) | (7u << 21) | (7u << 24) | (7u << 27);
    REG(ADC1, 0x00) = 1;
    REG(ADC1, 0x08) |= 1;
    while (!(REG(ADC1, 0x00) & 1)) {}
    for (;;) {
        for (unsigned ch = 6; ch <= 9; ++ch) {
            REG(ADC1, 0x30) = ch << 6; // one regular conversion
            REG(ADC1, 0x08) |= 1u << 2;
            while (!(REG(ADC1, 0x00) & 4)) {}
            number(REG(ADC1, 0x40) & 4095u);
            if (ch < 9) send(',');
        }
        text("\r\n");
        delay(150000);
    }
}
