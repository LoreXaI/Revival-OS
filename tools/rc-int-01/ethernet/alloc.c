/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Predicate truth table. Include artificial context combinations to isolate each guard.
 * No kernel memory allocator or real mapping is involved. */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdalign.h>
typedef uintptr_t dma_addr_t;
struct device { struct device *parent; };
struct net_device { struct device dev; };
struct mv643xx_eth_private { struct net_device *dev; int skb_size; int napi; };
struct sk_buff { unsigned char *data, *end; };
static struct sk_buff buf;
static alignas(32) unsigned char storage[32 + 1536];
static int calls, frees, maps, selected, failure, bits;
#define in_serving_softirq() (bits & 1)
#define irqs_disabled() (bits & 2)
#define in_hardirq() (bits & 4)
#define SKB_DMA_REALIGN 0
#define DMA_FROM_DEVICE 7

static struct sk_buff *allocate(bool napi, int len)
{
    assert(!calls++);
    selected = napi;
    int pad = 32 + (napi ? NET_IP_ALIGN : 0);
    assert(len + pad == sizeof storage);
    buf = (struct sk_buff){storage + pad, storage + pad + len};
    return failure == 1 ? NULL : &buf;
}
static dma_addr_t dma_map_single(struct device *d, unsigned char *ptr, int size, int dir)
{
    assert(!maps++ && d && dir == DMA_FROM_DEVICE);
    assert(ptr == storage + 32 && size == 1536);
    return failure == 2 ? 0 : (uintptr_t)ptr;
}
#define netdev_alloc_skb(dev,len) allocate(false, len)
#define napi_alloc_skb(napi,len) allocate(true, len)
#define skb_reserve(s,k) ((s)->data += (k))
#define skb_end_pointer(s) ((s)->end)
#define dma_mapping_error(dev,dma) (!(dma))
#define dev_kfree_skb_any(s) assert((s) == &buf && !frees++)
#include "allocator.h"

int main(void)
{
    struct device parent = {0};
    struct net_device dev = { .dev.parent = &parent };
    struct mv643xx_eth_private port = { .dev = &dev, .skb_size = 1536 };
    unsigned bitmap = 0;
    for (bits = 0; bits < 8; bits++) {
        for (failure = 0; failure < 3; failure++) {
            dma_addr_t dma = 0;
            int size = 0;
            calls = frees = maps = selected = 0;
            struct sk_buff *skb = mem01_get_skb(&port, &dma, &size);
            assert(calls == 1 && frees == (failure == 2) && maps == (failure != 1));
            assert(selected == (R1 && NET_IP_ALIGN == 2 && bits == 1));
            if (selected)
                bitmap |= 1U << bits;
            if (failure) {
                assert(!skb);
            } else {
                assert(skb == &buf && size == 1536 && dma == (uintptr_t)(storage + 32));
                assert(skb->data == storage + 34 && skb->data + 14 == storage + 48);
            }
        }
    }
    printf("%u\n", bitmap);
}
