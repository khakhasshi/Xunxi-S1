// SPDX-License-Identifier: MIT
// QEMU-only 0x14 gateway. Request and reply joint angles are centidegrees.
#include "b2.h"

static int toward(int old, int target, int step) {
    if (target > old + step) return old + step;
    if (target < old - step) return old - step;
    return target;
}

void vector_step(const Command *cmd, const Raw *raw, const VectorSet *v, uint32_t dt) {
    int16_t before[15];
    for (unsigned j=0;j<15;j++) before[j]=status.joints[j];
    control_step(cmd,raw,dt);
    if (status.faults || status.mode==OFF) return;
    bool driving=status.mode==DRIVE;
    if (cmd->gait || cmd->speed_mm_s || cmd->steer_mdeg ||
        v->winch < -160 || v->winch > 300 || (!driving && v->winch)) {
        trip(COMMAND); return;
    }
    for (unsigned j=0;j<15;j++) {
        int limit=j%3==1 ? 2800 : 3800;
        if (v->joints[j]<-limit || v->joints[j]>limit) { trip(COMMAND); return; }
    }
    for (unsigned w=0;w<4;w++) {
        int duty=v->wheels[w];
        if (duty < -600 || duty > 600 || (!driving && duty)) { trip(COMMAND); return; }
        if (status.payout_mm>=9800 && (duty>0 || v->winch>0)) { trip(LIMIT); return; }
    }
    for (unsigned j=0;j<15;j++) status.joints[j]=toward(before[j],v->joints[j],25*(int)dt/10);
    int factor=status.pull_cn>350 ? (600-status.pull_cn)*4 : 1000;
    for (unsigned w=0;w<4;w++) {
        status.wheels[w]=driving ? toward(status.wheels[w],v->wheels[w]*factor/1000,8*(int)dt) : 0;
        if (status.wheels[w]) status.flags|=ENABLE;
    }
    if (factor<1000) status.flags|=DERATE;
    status.pwm=status.wheels[0]; // B02 stall supervisor uses its own encoder and duty.
    status.winch=driving ? v->winch*factor/1000 : 0;
}
