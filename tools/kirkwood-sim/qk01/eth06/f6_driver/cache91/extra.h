/* SPDX-License-Identifier: GPL-2.0-only */
struct c91_time {
	u64 count, total, low, high, errors, zeros;
	unsigned int skip;
};

struct c91_work {
	u64 gets, puts, pages, consumed;
};

struct c91_turn {
	struct cache90 base;
	u64 pages, miss, first, roll, changed, small, emergency;
	u64 tx_napi, tx_stock, tx_missing, tx_error;
	/* Batch durations grouped by observed bulk/flush/page boundaries. */
	union {
		struct {
			struct c91_time plain, special;
			struct c91_work work[2];
		};
		struct {
			struct c91_time alloc, drain, boundary;
		};
		struct c91_time pair;
	};
	unsigned int mode;
};

struct c91_bank {
	struct c91_turn tx, rx;
	unsigned int live, last, generation, profile;
};
