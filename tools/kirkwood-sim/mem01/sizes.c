#include <linux/netdevice.h>
#include <linux/skbuff.h>
#include <net/page_pool/helpers.h>
#define MEASURE(sym, value) const char mem01_##sym[(value) + 1] = {0}
MEASURE(page, PAGE_SIZE);
MEASURE(shared, sizeof(struct skb_shared_info));
MEASURE(skb, sizeof(struct sk_buff));
MEASURE(head, SKB_WITH_OVERHEAD(PAGE_SIZE));
MEASURE(true0, SKB_TRUESIZE(0));
MEASURE(line, SMP_CACHE_BYTES);
MEASURE(ip, NET_IP_ALIGN);
MEASURE(pad, SMP_CACHE_BYTES > 32 ? SMP_CACHE_BYTES : 32);
MEASURE(pool, sizeof(struct page_pool));
MEASURE(slot, sizeof(void *));
MEASURE(ring, sizeof(struct ptr_ring));
MEASURE(page_struct, sizeof(struct page));
MEASURE(xa, sizeof(struct xa_node));
