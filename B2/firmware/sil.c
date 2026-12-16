// SPDX-License-Identifier: MIT
// The QEMU board models USART1, SysTick, NVIC and the CPU, not physical GPIO.
// The plant consumes the same output values in the signed telemetry frames.
#include "b2.h"
void board_init(void) {}
void board_safe(void) {}
void board_drive(const Telemetry *t) {
    (void)t;
}
