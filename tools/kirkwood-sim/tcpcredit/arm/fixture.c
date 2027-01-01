/* SPDX-License-Identifier: GPL-2.0-only */
/* No socket and no I/O. Exercise the exact helper bodies and return
 * to native credit before the stock non-shrink window floor.
 */
#include <arpa/inet.h>
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
typedef uint32_t u32;
typedef uint16_t u16;
#include <stdbool.h>
#define __force
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x,y) ((x) = (y))
struct sock { u32 sk_rcv_saddr, sk_daddr; u16 sk_family, sk_num, sk_dport; };
#include "helpers.h"

int main(void)
{
	struct sock sk = { htonl(0xc6120001), htonl(0xc6120002), AF_INET, 4224, htons(6000) };
	const u32 caps[] = {0, 1, 65535, 65536, 65537, 131072, 196608, 262144, 524288, ~0U};
	const u32 windows[] = {0,1,1448,65535,65536,65537,131072,262144,524288,1048576};
	unsigned vectors = 0;
	for (unsigned m = 0; m < 4; ++m)
	for (unsigned c = 0; c < sizeof(caps)/sizeof(caps[0]); ++c)
	for (unsigned w = 0; w < sizeof(windows)/sizeof(windows[0]); ++w)
	for (unsigned i = 0; i < 6; ++i) {
		struct sock s = sk;
		u32 limit = caps[c], native = windows[w], expected = native;
		if (i == 1) s.sk_num = 2049;
		if (i == 2) s.sk_num = 22;
		if (i == 3) s.sk_family = AF_INET6;
		if (i == 4) s.sk_daddr = htonl(0x7f000001);
		if (i == 5) s.sk_rcv_saddr = htonl(0xc6120003);
		revival_tc_set(m, limit);
		if (i < 2 && native > limit &&
		    (limit == 65536 || limit == 131072 || limit == 262144 || limit == 524288) &&
		    ((TC_ALLOW_C1 && m == 1) || (TC_ALLOW_C2 && m == 2)))
			expected = limit;
		assert(revival_tc_window(&s, native) == (m == 1 ? native : expected));
#if TC_ALLOW_C1
		revival_tc_adjust(&s);
#endif
		assert(revival_tc_window(&s, native) == expected);
		s.sk_dport = htons(6001);
		assert(revival_tc_window(&s, native) == (m == 1 ? native : expected));
		s.sk_dport = sk.sk_dport;
		revival_tc_set(0, 0);
		assert(revival_tc_window(&s, native) == native);
		++vectors;
	}
#if TC_ALLOW_C1
	revival_tc_set(1,65536);
	revival_tc_adjust(&sk);
	revival_tc_set(1,131072);
	assert(revival_tc_window(&sk,262144) == 262144);
	revival_tc_adjust(&sk);
	assert(revival_tc_window(&sk,262144) == 131072);
#endif
	printf("%u\n", vectors);
	return 0;
}
