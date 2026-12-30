/* SPDX-License-Identifier: GPL-2.0 */
/* DIAG v2. Single-core ARM, periodic tick, PREEMPT_NONE only. */
#ifndef _LINUX_PHY01_H
#define _LINUX_PHY01_H
#include <linux/compiler.h>
#include <linux/types.h>

extern u32 hr_diag_control;
extern u64 hr_diag_until;
#define PHY_MASK (1U | 2U | 64U | 128U | 256U | 512U)
#define PHY_HR (2U << 16)
#define PHY_DECIDE 512U

void phy01_put(unsigned int group, unsigned int event, const u32 *args);

static inline bool phy_on(unsigned int group)
{
	return unlikely(READ_ONCE(hr_diag_control) & (1U << (group - 1)));
}
#define PHY(g, e, ...) do { \
	if (phy_on(g)) \
		phy01_put(g, e, (const u32[12]){ __VA_ARGS__ }); \
} while (0)
#endif
