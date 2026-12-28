// SPDX-License-Identifier: GPL-2.0-only
/* Compiled after net/core/skbuff.c, never linked or run. The ARM compiler
 * must fold every expression to an immediate in the named ELF section.
 */
#define M4_U32(x) asm volatile(".pushsection .mem04,\"a\"\n" \
                               ".long %c0\n.popsection" : : "i" (x))

static __used void mem04_layout(void)
{
	struct sk_buff skb = {};
	unsigned char head[640] __aligned(SMP_CACHE_BYTES);

	BUILD_BUG_ON(SKB_SMALL_HEAD_CACHE_SIZE > sizeof(head));
	BUILD_BUG_ON(SKB_HEAD_ALIGN(MAX_TCP_HEADER) > SKB_SMALL_HEAD_CACHE_SIZE);
	__finalize_skb_around(&skb, head, SKB_SMALL_HEAD_CACHE_SIZE);
	M4_U32(sizeof(void *));
	M4_U32(SMP_CACHE_BYTES);
	M4_U32(sizeof(struct sk_buff));
	M4_U32(sizeof(struct skb_shared_info));
	M4_U32(SKB_DATA_ALIGN(sizeof(struct sk_buff)));
	M4_U32(SKB_DATA_ALIGN(sizeof(struct skb_shared_info)));
	M4_U32(MAX_TCP_HEADER);
	M4_U32(GRO_MAX_HEAD_PAD);
	M4_U32(SKB_HEAD_ALIGN(MAX_TCP_HEADER));
	M4_U32(SKB_SMALL_HEAD_SIZE);
	M4_U32(SKB_SMALL_HEAD_CACHE_SIZE);
	M4_U32(SKB_TRUESIZE(0));
	M4_U32(skb_end_offset(&skb));
	M4_U32(skb.truesize);
	M4_U32(SKB_TRUESIZE(skb_end_offset(&skb)));
}
