/* SPDX-License-Identifier: GPL-2.0 */
/* Compile for the host and for the exact ARM userspace toolchain. */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include "decision.h"
int main(void)
{
    uint32_t starts[] = {0, 1, 0x7fffffff, 0xfffffffe, 0xffffffff};
    uint64_t ns[] = {0, 1, 1999999, 2000000, 2000001, 9999999, 10000000};
    uint32_t masks[] = {0, 1, 8, 10, 0x3ff};
    unsigned tests = 0;
    for (unsigned i = 0; i < 5; i++)
    for (unsigned tick = 0; tick <= 2; tick++)
    for (unsigned j = 0; j < 7; j++)
    for (unsigned m = 0; m < 5; m++)
    for (int r = 1; r <= 10; r++)
    for (int b = 0; b < 16; b++) {
        uint32_t end = starts[i] + 1, now = starts[i] + tick;
        int need = b & 1, daemon = b & 2, hr = b & 4, valid = b & 8;
        int alive = (int32_t)(now - end) < 0;
        unsigned f = hr_reason(alive, ns[j], need, r, masks[m], daemon, hr, valid);
        int can = !need && r > 1 && masks[m];
        int ref = can && !tick;
        int high = can && ns[j] < 2000000;
        assert(!!(f & HR_REF_AGAIN) == ref);
        assert(!!(f & HR_NS_AGAIN) == high);
        assert(!!(f & HR_AGAIN) == (valid && hr ? high : ref));
        assert(!!(f & HR_JIFFY) == !!tick && !!(f & HR_ELAPSED) == (ns[j] >= 2000000));
        assert(!!(f & HR_LAST) == (r == 1) && !!(f & HR_RESCHED) == !!need);
        assert(!!(f & HR_EMPTY) == !masks[m] && !!(f & HR_KTHREAD) == !!daemon);
        assert(!!(f & HR_FALLBACK) == !valid && !!(f & HR_SELECTED) == (hr && valid));
        tests++;
    }
    printf("PASS %u\n", tests);
}
