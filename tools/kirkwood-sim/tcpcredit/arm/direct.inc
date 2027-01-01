/* C2-only lower bound. Keep the same scope as credit.inc. */
#define TC_COUNT(i) do { } while (0)
#ifdef TC_INPUT
u32 revival_tc_word = ~0U;
void revival_tc_set(u32 mode, u32 profile);

void revival_tc_set(u32 mode, u32 profile)
{
	if (mode != 2 || !(profile == 65536 || profile == 131072 ||
			   profile == 262144 || profile == 524288))
		profile = ~0U;
	WRITE_ONCE(revival_tc_word, profile);
}
#else
extern u32 revival_tc_word;
static __always_inline u32 revival_tc_window(struct sock *sk, u32 window)
{
	u32 limit = READ_ONCE(revival_tc_word);

	return window > limit && revival_tc_match(sk) ? limit : window;
}
#endif
