/* SPDX-License-Identifier: GPL-2.0 */
#ifndef _LINUX_PHY01_H
#define _LINUX_PHY01_H
#include <linux/compiler.h>
#include <linux/types.h>

extern unsigned int phy01_mask, phy01_port;
void phy01_put(unsigned int group, unsigned int event, const u32 *args);
u32 phy01_tag(const void *p);
static inline bool phy_on(unsigned int group)
{
	return unlikely(READ_ONCE(phy01_mask) & (1U << (group - 1)));
}
static inline bool phy_port(unsigned int group, u16 local, u16 remote)
{
	unsigned int p;

	if (!phy_on(group))
		return false;
	p = READ_ONCE(phy01_port);
	return p == local || p == remote;
}
#define PHY(g, e, ...) do { \
	if (phy_on(g)) \
		phy01_put(g, e, (const u32[12]){ __VA_ARGS__ }); \
} while (0)
#endif
