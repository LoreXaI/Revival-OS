/* SPDX-License-Identifier: GPL-2.0-only */
/* TCP-CREDIT-01 guest only. One writer, at most one stream per service
 * for C1, private point-to-point IPv4 pair. No network or proc setup.
 */
static __always_inline bool revival_tc_match(const struct sock *sk)
{
	return sk->sk_family == AF_INET &&
	       sk->sk_rcv_saddr == htonl(0xc6120001) &&
	       sk->sk_daddr == htonl(0xc6120002) &&
	       (sk->sk_num == 4224 || sk->sk_num == 2049);
}

#ifdef TCP_CREDIT_TRACE
extern u32 revival_tc_stats[7];
#define TC_COUNT(i) do { if (revival_tc_match(sk)) revival_tc_stats[i]++; } while (0)
#else
#define TC_COUNT(i) do { } while (0)
#endif

extern u32 revival_tc_word;
#if TC_ALLOW_C1
extern u32 revival_tc_slot[2];
static __always_inline u32 *revival_tc_key(struct sock *sk)
{
	return &revival_tc_slot[sk->sk_num == 2049];
}
#endif

#ifdef TC_INPUT
u32 revival_tc_word;
#if TC_ALLOW_C1
u32 revival_tc_slot[2];
#endif
u32 revival_tc_mode, revival_tc_profile;
void revival_tc_set(u32 mode, u32 profile);

/* Publish as one word. High 16 bits are a generation token, low 10 bits
 * the cap in KiB. Bit 10 selects C1. A free/invalid profile always wins.
 */
void revival_tc_set(u32 mode, u32 profile)
{
	u32 token = (READ_ONCE(revival_tc_word) & 0xffff0000) + 0x10000;

	if (!((TC_ALLOW_C1 && mode == 1) || (TC_ALLOW_C2 && mode == 2)) ||
	    !(profile == 65536 || profile == 131072 ||
	      profile == 262144 || profile == 524288)) {
		mode = 0;
		profile = 0;
	}
#if TC_ALLOW_C1
	WRITE_ONCE(revival_tc_slot[0], 0);
	WRITE_ONCE(revival_tc_slot[1], 0);
#endif
	WRITE_ONCE(revival_tc_mode, mode);
	WRITE_ONCE(revival_tc_profile, profile);
	WRITE_ONCE(revival_tc_word, token | ((mode == 1) << 10) | (profile >> 10));
}
#if TC_ALLOW_C1
static inline void revival_tc_adjust(struct sock *sk)
{
	u32 w = READ_ONCE(revival_tc_word);

	if ((w & 1024) && revival_tc_match(sk)) {
		TC_COUNT(4);
		WRITE_ONCE(*revival_tc_key(sk), (w & 0xffff0000) | (__force u16)sk->sk_dport);
	}
}
#endif
#else
static __always_inline u32 revival_tc_window(struct sock *sk, u32 window)
{
	u32 w = READ_ONCE(revival_tc_word);
	u32 limit = (w & 1023) << 10;

	if (!limit || window <= limit || !revival_tc_match(sk))
		return window;
#if TC_ALLOW_C1
	if ((w & 1024) && READ_ONCE(*revival_tc_key(sk)) !=
	    ((w & 0xffff0000) | (__force u16)sk->sk_dport))
		return window;
#endif
	TC_COUNT(6);
	return limit;
}
#endif
