// SPDX-License-Identifier: MIT
// S1 experimental scan profile. Never linked into the physical bench image.
#if !defined(S1_ARRAY_SIL) || !defined(S1_SIL)
#error "The four-node scan extension is for the QEMU research target only"
#endif
#include "b2.h"

void array_step(const Command *cmd, const Raw *raw, uint32_t dt_ms) {
    const bool scanning = cmd->op == SAMPLE && (cmd->gait == 2 || cmd->gait == 3);
    Command base = *cmd;
    if (scanning) base.gait = 0;
    control_step(&base, raw, dt_ms);
    if (status.mode != SAMPLE || status.faults || !(status.flags & BRAKE)) return;

    // A braked full-amplitude land wave saturates the middle joints. Keep a
    // small rear bend and sweep the nose. Positive side is world +Y at startup.
    static const int16_t pose[15] = {-23000, 0, -10000, -3000, 0, -1000, 0, 0,
                                    0, 1000, 0, 3000, 10000, 0, 0};
    static const int16_t pitch[5] = {-500, -450, -450, -450, -230};
    const int sign = cmd->gait == 2 ? 1 : (cmd->gait == 3 ? -1 : 0);
    const int limit = 25 * (int)dt_ms; // mdeg, 25 degrees/s
    for (int i = 0; i < 15; ++i) {
        int target = (i % 3 == 1) ? pitch[i / 3] : sign * pose[i];
        int change = target - status.joints[i];
        if (change > limit) change = limit;
        if (change < -limit) change = -limit;
        status.joints[i] += change;
    }
}
