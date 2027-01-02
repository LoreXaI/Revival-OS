// SPDX-License-Identifier: GPL-2.0-only
/* Host differential harness for the exact ractl_max_pages function bodies. */
#include <limits.h>
#include <stdio.h>
#define min(a,b) ((a) < (b) ? (a) : (b))
struct backing_dev_info { unsigned long io_pages; };
struct mapping { struct backing_dev_info *host; };
struct ra { unsigned long ra_pages; };
struct readahead_control { struct mapping *mapping; struct ra *ra; };
static int calls;
static struct backing_dev_info *inode_to_bdi(struct backing_dev_info *host)
{
	calls++;
	return host;
}

#define ractl_max_pages original
#include "ref.inc"
#undef ractl_max_pages
#include "lazy.inc"

int main(void)
{
	struct backing_dev_info bdi;
	struct mapping map = { &bdi };
	struct ra ra;
	struct readahead_control ctl = { &map, &ra };
	unsigned long io[] = {0, 1, 16, 31, 32, 33, 64, 128, 256, 511, 512,
			      1024, 65535, 0x7fffffff, 0xffffffff, ULONG_MAX};
	int cases = 0, skipped = 0;

	for (unsigned i = 0; i < sizeof(io)/sizeof(io[0]); ++i) {
		bdi.io_pages = io[i];
		for (ra.ra_pages = 0; ra.ra_pages <= 256; ++ra.ra_pages)
			for (unsigned long j = 0; j <= 514; ++j) {
				unsigned long n = j == 514 ? ULONG_MAX : j == 513 ? 0xffffffff : j;
				calls = 0;
				unsigned long a = original(&ctl, n);
				if (calls != 1)
					return 1;
				calls = 0;
				if (a != ractl_max_pages(&ctl, n) || calls != (n > ra.ra_pages))
					return 2;
				cases++;
				skipped += !calls;
			}
	}
	printf("{\"cases\":%d,\"skipped\":%d,\"host_long_bits\":%zu}\n",
	       cases, skipped, sizeof(unsigned long)*CHAR_BIT);
}
