/*
 * Host boundaries around the extracted driver functions in rx.inc. CPU range
 * checks apply to every READ_ONCE in cb128_copy. No MAC, bus or time model.
 */
#include <assert.h>
#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* Fail closed even under NDEBUG. Negative controls require the exact veto. */
#undef assert
#define assert(cond) do { if (!(cond)) { fprintf(stderr, "VETO %s\n", #cond); exit(2); } } while (0)

typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uintptr_t dma_addr_t;
#define noinline __attribute__((noinline))
#define DMA_FROM_DEVICE 2
#define ETH_HLEN 14
#define SKB_DMA_REALIGN 0
#define CHECKSUM_UNNECESSARY 1
#define min(x,y) ((x)<(y)?(x):(y))
#define unlikely(x) (x)
#define ALIGN(x,n) (((x)+(n)-1)&~((n)-1))
#define IS_ALIGNED(x,n) (((x)&((n)-1))==0)

struct sk_buff {
    _Alignas(32) u8 bytes[1600];
    u8 *data, *base;
    dma_addr_t handle;
    int len, size, pfmemalloc, ip_summed, protocol;
    enum { FREE, ALLOCATED, MAPPED, CPU_SYNCED, UNMAPPED } owner;
};
struct device { struct device *parent; };
struct net_device_stats { int rx_packets, rx_bytes, rx_errors, rx_dropped; };
struct net_device { struct device dev; struct net_device_stats stats; };
struct rx_desc { unsigned cmd_sts; dma_addr_t buf_ptr; int byte_cnt, buf_size; };
struct rx_queue {
    int index, rx_desc_area_size, rx_ring_size, rx_curr_desc, rx_used_desc, rx_desc_count, rx_parked;
    struct rx_desc *rx_desc_area;
    struct sk_buff **rx_skb;
};
struct mv643xx_eth_private {
    struct net_device *dev;
    int work_rx, work_rx_refill, oom, skb_size, napi, rx_desc_sram_size;
    struct rx_queue *rxq;
};
static struct net_device net;
static struct device parent;
static struct rx_queue q;
static struct mv643xx_eth_private port;
static struct rx_desc desc[128];
static struct sk_buff buffers[128], *slots[128], copy;
static struct sk_buff *rx;
static int barriers, stopped, read_barrier, count, expected_copy, cursor, sync_size;
static int bad_dma, bad_cpu, attempt, fault, delivered;
static unsigned maps, unmaps, copied, processed, dropped, wraps, stops, alloc_fails, map_fails;
static unsigned long long cpu_bytes, dev_bytes, delivered_bytes;
static u8 original[1536];
enum { NORMAL, ALLOC_SMALL, RESERVE_SMALL, ALIGN_SMALL, RESERVE_RX, ALLOC_RX, MAP_RX };

#define rxq_to_mp(queue) (&port)
#define rmb() (++read_barrier)
#define wmb() (++barriers)
#define net_ratelimit() 0
#define netdev_err(...) ((void)0)
#define iounmap(...) ((void)0)
#define dma_free_coherent(...) ((void)0)
#define kfree(...) ((void)0)
#define skb_reserve(s,n) ((s)->data += (n))
#define skb_end_pointer(s) ((s)->base + (s)->size)
#define dma_mapping_error(dev,addr) ((addr)==0)
#define eth_type_trans(s,dev) 1

static struct sk_buff *allocate(struct sk_buff *s, int size, int offset)
{
    assert(s->owner == FREE);
    s->owner = ALLOCATED;
    s->base = s->data = s->bytes + offset;
    s->size = size;
    s->len = s->ip_summed = s->pfmemalloc = s->protocol = 0;
    memset(s->bytes, 0x5e, sizeof(s->bytes));
    return s;
}

static struct sk_buff *netdev_alloc_skb(struct net_device *dev, int size)
{
    assert(dev == &net && !slots[q.rx_used_desc]);
    if (fault == ALLOC_RX) {
        alloc_fails++;
        return NULL;
    }
    return allocate(&buffers[q.rx_used_desc], size, bad_cpu ? 1 : 0);
}

static struct sk_buff *netdev_alloc_skb_ip_align(struct net_device *dev, int size)
{
    assert(read_barrier && dev == &net && size == count-6);
    attempt++;
    if (fault == ALLOC_SMALL)
        return NULL;
    allocate(&copy, size, fault == ALIGN_SMALL ? 0 : 2);
    copy.pfmemalloc = fault == RESERVE_SMALL;
    return &copy;
}

static void dev_kfree_skb_any(struct sk_buff *s)
{
    assert(s->owner == ALLOCATED || s->owner == UNMAPPED);
    s->owner = FREE;
}

#define dev_kfree_skb dev_kfree_skb_any
#define dev_consume_skb_any dev_kfree_skb_any

static dma_addr_t dma_map_single(struct device *dev, u8 *p, int len, int dir)
{
    struct sk_buff *s = &buffers[q.rx_used_desc];
    assert(dev == &parent && dir == DMA_FROM_DEVICE && s->base == p);
    assert(s->owner == ALLOCATED && s->size == len);
    if (fault == MAP_RX) {
        map_fails++;
        return 0;
    }
    maps++;
    s->owner = MAPPED;
    return s->handle = 0x10000 + q.rx_used_desc*2048 + bad_dma;
}

static void dma_unmap_single(struct device *dev, dma_addr_t addr, int len, int dir)
{
    unsigned index = (addr-0x10000)/2048;
    assert(index < (unsigned)q.rx_ring_size);
    struct sk_buff *s = &buffers[index];
    assert(dev == &parent && dir == DMA_FROM_DEVICE && s->handle == addr);
    assert((stopped || (read_barrier && s == rx)) && s->owner == MAPPED && s->size == len);
    unmaps++;
    s->owner = UNMAPPED;
}

static void dma_sync_single_for_cpu(struct device *dev, dma_addr_t addr, int len, int dir)
{
    assert(dev == &parent && dir == DMA_FROM_DEVICE && rx->handle == addr);
    assert(expected_copy && read_barrier && rx->owner == MAPPED && copy.owner == ALLOCATED);
    assert(len == (PREFIX ? ALIGN(count,32) : rx->size) && len <= rx->size);
    sync_size = len;
    cpu_bytes += len;
    cursor = 2;
    rx->owner = CPU_SYNCED;
}

static void observe(const void *p, int bytes)
{
    assert(rx->owner == CPU_SYNCED && p == rx->base + cursor);
    assert(IS_ALIGNED((uintptr_t)p,bytes));
    cursor += bytes;
    assert(cursor <= sync_size && cursor <= count-4);
}

#define READ_ONCE(x) ({ const __typeof__(x) *_p = &(x); observe(_p,sizeof(*_p)); *_p; })

static void dma_sync_single_for_device(struct device *dev, dma_addr_t addr, int len, int dir)
{
    assert(dev == &parent && dir == DMA_FROM_DEVICE && rx->handle == addr);
    assert(rx->owner == CPU_SYNCED && cursor == count-4 && len == rx->size);
    assert(!memcmp(original, rx->base, len) && !memcmp(copy.data, original+2, count-6));
    assert(copy.data[-1] == 0x5e && copy.data[count-6] == 0x5e);
    dev_bytes += len;
    rx->owner = MAPPED;
    copied++;
}

static void skb_put(struct sk_buff *s, int len)
{
    assert(s == (expected_copy ? &copy : rx));
    assert(s->owner == (expected_copy ? ALLOCATED : UNMAPPED));
    assert(len == count-6 && len >= ETH_HLEN && len <= s->size);
    assert(!memcmp(s->data, original+2, len));
    s->len = len;
}

static void napi_gro_receive(int *napi, struct sk_buff *s)
{
    assert(napi == &port.napi && s->protocol && s->ip_summed == (count & 1));
    delivered++;
    delivered_bytes += s->len;
    /* Model a stack write on its private linear allocation. */
    memset(s->data, 0x9c, s->len);
    dev_kfree_skb_any(s);
}

static void rxq_disable(struct rx_queue *queue)
{
    assert(queue == &q && !stopped);
    stopped = 1;
    stops++;
}

#include "rx.inc"

static void invariant(void)
{
    int parked = 0;
    assert(q.rx_desc_count >= 0 && q.rx_desc_count <= q.rx_ring_size);
    assert(q.rx_used_desc == (q.rx_curr_desc + q.rx_desc_count) % q.rx_ring_size);
    for (int i = 0; i < q.rx_ring_size; i++) {
        int n = (q.rx_curr_desc+i) % q.rx_ring_size;
        struct sk_buff *s = slots[n];
        if (!s) {
            assert(i >= q.rx_desc_count && buffers[n].owner == FREE);
            continue;
        }
        assert(s == &buffers[n] && s->owner == MAPPED && s->data == s->base+2);
        assert(s->size == desc[n].buf_size && s->handle == desc[n].buf_ptr);
        if (i < q.rx_desc_count)
            assert(desc[n].cmd_sts == (BUFFER_OWNED_BY_DMA | RX_ENABLE_INTERRUPT));
        else {
            assert(!(desc[n].cmd_sts & BUFFER_OWNED_BY_DMA));
            parked++;
        }
    }
    assert(q.rx_parked == parked && maps-unmaps == (unsigned)(q.rx_desc_count+parked));
    assert(copy.owner == FREE);
}

static void refill(int budget, int failure)
{
    int done = 0, oom = 0, limit = min(budget,16);
    for (; done < limit && done + q.rx_desc_count < q.rx_ring_size; done++) {
        if (failure && !slots[(q.rx_used_desc+done) % q.rx_ring_size]) {
            oom = 1;
            break;
        }
    }
    int before = q.rx_desc_count;
    fault = failure;
    barriers = port.oom = 0;
    int charged = mv643xx_eth_refill_turn(&port, 0, budget);
    assert(charged == done+oom && barriers == done*2 && port.oom == oom);
    assert(q.rx_desc_count == before+done && (!oom || port.work_rx_refill));
    invariant();
}

static void begin(int n, int size, int alignment)
{
    stopped = 0;
    bad_dma = alignment == 1;
    bad_cpu = alignment == 2;
    net = (struct net_device){.dev.parent = &parent};
    port = (struct mv643xx_eth_private){.dev = &net, .rxq = &q, .skb_size = size};
    q = (struct rx_queue){.rx_ring_size = n, .rx_skb = slots, .rx_desc_area = desc};
    while (q.rx_desc_count < n)
        refill(32,NORMAL);
    assert(!rxq_process(&q,1)); /* OWN still set. */
    invariant();
}

static void receive(int bytes, unsigned int status, int failure)
{
    assert(q.rx_desc_count > 0);
    int index = q.rx_curr_desc;
    rx = slots[index];
    count = bytes;
    fault = failure;
    rx->pfmemalloc = fault == RESERVE_RX;
    for (int i = 0; i < rx->size; i++)
        rx->base[i] = original[i] = (u8)(i*11 + processed*7 + index);
    desc[index].cmd_sts = status | ((count & 1) ? LAYER_4_CHECKSUM_OK : 0);
    desc[index].byte_cnt = count;
    int valid = status == (RX_FIRST_DESC|RX_LAST_DESC) && count >= 20 && count <= rx->size;
    int eligible = !REFERENCE && valid && count <= 128 && !bad_cpu && !bad_dma &&
                   rx->size == 1536 && !rx->pfmemalloc;
    expected_copy = eligible && fault == NORMAL;
    struct net_device_stats old = net.stats;
    delivered = attempt = read_barrier = 0;
    int before = q.rx_desc_count;
    unsigned previous = copied;
    assert(!rxq_process(&q,0) && !read_barrier && q.rx_desc_count == before);
    assert(rxq_process(&q,1) == 1 && read_barrier == 1 && port.work_rx_refill);
    assert(attempt == eligible && delivered == valid && copied-previous == (unsigned)expected_copy);
    assert(net.stats.rx_packets == old.rx_packets+1);
    assert(net.stats.rx_bytes == old.rx_bytes+(count < 2 ? 0 : count-2));
    assert(net.stats.rx_dropped == old.rx_dropped+!valid);
    assert(net.stats.rx_errors == old.rx_errors+!!(status & ERROR_SUMMARY));
    assert(q.rx_desc_count == before-1 && !!slots[index] == expected_copy);
    if (expected_copy)
        assert(rx->owner == MAPPED && !memcmp(original,rx->base,rx->size));
    processed++;
    dropped += !valid;
    wraps += !q.rx_curr_desc;
    invariant();
}

static void teardown(void)
{
    rxq_deinit(&q);
    assert(stopped && !q.rx_desc_count && !q.rx_parked && maps == unmaps);
    for (int i = 0; i < q.rx_ring_size; i++)
        assert(buffers[i].owner == FREE && !slots[i]);
}

int main(void)
{
    const unsigned both = RX_FIRST_DESC|RX_LAST_DESC;
    /* All small lengths including invalid and immediately outside MTU. */
    for (int f = 0; f < 8; f++) {
        unsigned status = ((f&1)?RX_FIRST_DESC:0) | ((f&2)?RX_LAST_DESC:0) |
                          ((f&4)?ERROR_SUMMARY:0);
        begin(1,1536,0);
        for (int n = 0; n <= 1537; n++) {
            receive(n,status,NORMAL);
            refill(1,NORMAL);
        }
        receive(65535,status,NORMAL);
        teardown();
    }
    for (int n = 20; n <= 128; n++) {
        for (int fail = ALLOC_SMALL; fail <= RESERVE_RX; fail++) {
            begin(1,1536,0);
            receive(n,both,fail);
            teardown();
        }
        for (int alignment = 0; alignment <= 2; alignment++) {
            begin(1,alignment ? 1536 : 1504,alignment);
            receive(n,both,NORMAL);
            teardown();
        }
    }
    /* Every ordered hole/parked suffix on a short ring. Stop immediately,
     * at the first unfillable hole, or after a successful retry. */
    unsigned sequences = 0;
    for (int ring = 1; ring <= 8; ring *= 2)
        for (int used = 0; used <= ring; used++)
            for (int mask = 0; mask < (1<<used); mask++)
                for (int stage = 0; stage <= 3; stage++) {
                    begin(ring,1536,0);
                    for (int j = 0; j < used; j++)
                        receive((mask & (1<<j)) ? 72 : 1518,both,NORMAL);
                    if (stage)
                        refill(16,stage == 1 ? ALLOC_RX : MAP_RX);
                    if (stage == 3)
                        refill(16,NORMAL);
                    teardown();
                    sequences++;
                }
    /* Ring 128 at wrap, independent refill credits, mixed ACK-size,
     * full frames, corrupt status, and a final non-refilled suffix. */
    begin(128,1536,0);
    for (int round = 0; round < 16; round++) {
        for (int i = 0; i < 128; i++) {
            const int lengths[] = {95,96,97,127,128,129,72,1520};
            receive(lengths[(i+round)%8],both | (i%37 ? 0 : ERROR_SUMMARY),NORMAL);
        }
        if (round == 15) break;
        refill(64,MAP_RX);
        while (q.rx_desc_count < 128)
            refill(round+2,NORMAL);
    }
    teardown();
    printf("{\"processed\":%u,\"dropped\":%u,\"copied\":%u,\"frame_bytes\":%llu,"
           "\"cpu_sync_bytes\":%llu,\"device_sync_bytes\":%llu,\"maps\":%u,\"unmaps\":%u,"
           "\"alloc_failures\":%u,\"map_failures\":%u,\"fifo_sequences\":%u,"
           "\"teardowns\":%u,\"wraps\":%u}\n",
           processed,dropped,copied,delivered_bytes,cpu_bytes,dev_bytes,
           maps,unmaps,alloc_fails,map_fails,sequences,stops,wraps);
}
