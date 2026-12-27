// SPDX-License-Identifier: GPL-2.0-only
/* Internal H3 diagnostic. Neither exported nor used for policy. */
#ifndef REVIVAL_CACHE90_H
#define REVIVAL_CACHE90_H
struct cache90 {
	u64 valid, rejected, pre, post, pre_empty, post_empty;
	u64 gets, batches, heads, failed, puts, flushes;
	u64 referenced, fclone, poison;
	u64 high, with_bulk, empty_bulk, with_flush, high_flush;
	u64 opportunities, shortfall, opportunity_bulk, shortfall_bulk;
};

struct cache90 *cache90_enter(struct cache90 *c, unsigned int demand);
void cache90_leave(struct cache90 *c);
#endif
