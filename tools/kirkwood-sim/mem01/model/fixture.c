// SPDX-License-Identifier: GPL-2.0-only
// Independent host fixture, not Linux code. One command per poll, order-zero pages.
// Q is a bounded FIFO with delayed reclamation of consumed entries on ARM32.
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { FREE, FAST, PTR, DMA, STACK };
struct page { int owner, uses; };
static struct page pages[32768];
static int cache[128], queue[512], dev[128], head, tail, producer;
static int cap, limit, reject, direct, batch, consumer, count, fast;
static int fresh, live, sync_cpu, sync_dev, full, freed, reused;
static int failed, bulk, published, ret, n, ring_get;

static void start(void)
{
    memset(queue, 0, sizeof queue);
    memset(pages, 0, sizeof pages);
    memset(dev, 0, sizeof dev);
    failed = bulk = published = ret = n = ring_get = 0;
    fresh = live = sync_cpu = sync_dev = full = freed = reused = 0;
    head = tail = producer = consumer = count = fast = 0;
    batch = cap < 32 ? 1 : 16;
}

static void put(int p)
{
    assert(p && pages[p].owner == STACK);
    if (++ret && reject && ret % reject == 0)
        goto discard;
    sync_dev++;
    if (direct && fast < 128) {
        cache[fast++] = p;
        pages[p].owner = FAST;
        return;
    }
    if (queue[producer]) {
        ++full;
        goto discard;
    }
    queue[producer] = p;
    producer = (producer + 1) % cap;
    pages[p].owner = PTR;
    count++;
    return;
discard:
    pages[p].owner = FREE;
    freed++;
    live--;
}

static int get(void)
{
    if (!fast && !queue[head]) {
        bulk++;
        int filled = 0;
        while (live < limit && filled++ < 64) {
            assert(fresh + 1 < 32768);
            cache[fast++] = ++fresh;
            pages[fresh].owner = FAST;
            sync_dev++;
            live++;
        }
    }
    if (!fast) {
        while (fast < 64 && queue[head]) {
            int p = queue[head++];
            assert(count && pages[p].owner == PTR);
            pages[p].owner = FAST;
            cache[fast++] = p;
            ring_get++;
            count--;
            if (head-tail >= batch || head == cap) {
                for (int j = head; j > tail; )
                    queue[--j] = 0;
                tail = head;
            }
            if (head == cap)
                head = tail = 0;
        }
    }
    if (!fast) {
        failed++;
        return 0;
    }
    int p = cache[--fast];
    assert(pages[p].owner == FAST);
    pages[p].owner = DMA;
    reused += !!pages[p].uses++;
    return p;
}

static void emit(void)
{
    assert(live == n + count + fast && live == fresh - freed);
    printf("%d %d %d %d %d %d %d %d %d %d %d %d %d %d %d\n",
           n, fast, count, head, producer, fresh, freed, sync_cpu, sync_dev,
           reused, full, failed, bulk, published, ring_get);
}

int main(void)
{
    int polls;
    while (scanf("%d %d %d %d", &cap,&limit,&reject,&polls) == 4) {
        assert(cap > 0 && cap <= 512);
        start();
        for (int i = 0; i <= polls; ++i) {
            int pending[64], need, take = 0;
            if (i) {
                assert(scanf("%d %d",&take,&direct) == 2);
                assert(take >= 0 && take <= 64);
                if (take > n)
                    take = n;
                for (int j = 0; j < take; ++j) {
                    int p = dev[consumer];
                    assert(pages[p].owner == DMA);
                    pages[p].owner = STACK;
                    pending[j] = p;
                    ++sync_cpu;
                    --n;
                    consumer = (consumer + 1) % 128;
                }
                for (int j = 0; j < take; ++j)
                    put(pending[j]);
            }
            need = 128 - n;
            if (i && need > 64)
                need = 64;
            while (need--) {
                int p = get();
                if (!p)
                    break;
                dev[(consumer+n++)%128] = p;
                published++;
            }
            emit();
        }
    }
    return 0;
}
