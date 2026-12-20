// SPDX-License-Identifier: GPL-2.0-or-later
/* Disposable C2 test. Hardware, allocator, stack and time are host fixtures. */
#include <assert.h>
#include <errno.h>
#include <limits.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef unsigned u32;
typedef uint16_t u16;
typedef uintptr_t dma_addr_t;
struct rx_desc {
	u32 cmd_sts;
	u16 buf_size;
	u16 byte_cnt;
	dma_addr_t buf_ptr;
	u32 next_desc_ptr;
};
#include "extract.h"

static struct net_device ndev;
static struct mv643xx_eth_private port;
static struct rx_queue *q = &port.rxq[0];

static int start(int mtu)
{
	port.dev = &ndev;
	port.rx_ring_size = 128;
	port.rxq_count = port.txq_count = 1;
	ndev.mtu = mtu;
	return mv643xx_eth_open(&ndev);
}

static void setup(int mtu)
{
	assert(!start(mtu) && q->rx_desc_count == 128);
	verify_ring();
}

static int poll(int budget)
{
	int before = pages_out + ordinary;
	int old = ndev.stats.rx_packets;
	int ret = mv643xx_eth_poll(&port.napi,budget);
	assert(ret >= 0 && ret <= budget);
	assert(ndev.stats.rx_packets-old <= budget);
	if (!budget)
		assert(before == pages_out + ordinary);
	verify_ring();
	return ret;
}

static void drain(void)
{
	for (int n=0; n<16; n++)
		if (poll(64) < 64 && !port.oom)
			return;
	abort();
}

static void inject(int count, unsigned len, unsigned bits)
{
	assert(count <= q->rx_desc_count);
	for (int i=0; i<count; i++) {
		int slot = (q->rx_curr_desc+i)%128;
		struct rx_desc *d = q->rx_desc_area+slot;
		assert(d->cmd_sts & BUFFER_OWNED_BY_DMA);
		unsigned char *data = (void *)d->buf_ptr;
		assert(mapped(data));
		if (len + 6 <= d->buf_size)
			for (unsigned j=0; j<len; j++)
				data[j+2]=(unsigned char)(j+len);
		d->byte_cnt = len + 6;
		d->cmd_sts = bits;
	}
	port.work_rx = 1;
}

#define OK (RX_FIRST_DESC | RX_LAST_DESC | LAYER_4_CHECKSUM_OK)
int main(void)
{
	g = &port;
	setup(1500);
	assert(port.skb_size==1536);
	assert(!napi_allocations);
	soft = true;
	/* Late clone survives teardown. No release on the first put. */
	hold = true;
	inject(1,1514,OK);
	drain();
	assert(held && held->refs==1);
	hold = false;
	soft = false;
	void *old = q->rx_buf[q->rx_curr_desc];
	tx_timeout_task(NULL);
	assert(starts==2 && q->rx_curr_desc==1 && q->rx_buf[1]==old);
	verify_ring();
	soft = true;
	for (int n=0; n<20; n++) {
		inject(128, n%2 ? 64 : 1514, OK);
		assert(poll(64)==64);
		assert(poll(64)==64);
		assert(poll(64)==0);
		assert(q->rx_desc_count==128);
	}
	for (unsigned len=127; len<=129; len++) {
		inject(1,len,OK);
		drain();
	}
	assert(ndev.stats.rx_dropped==0);
	unsigned valid_frames = delivered, digest = checksum;
#ifdef R0
	/* Original deinit does not unmap live descriptors. Test normal RX and
	 * shut down this comparator only after explicitly draining its ring. */
	inject(128,64,OK);
	assert(rxq_process(q,128)==128);
	assert(q->rx_desc_count==0 && !active_maps);
	soft = false;
	assert(!mv643xx_eth_stop(&ndev));
	check_payload(held);
	release(held);
	assert(!ordinary && maps==unmaps);
#else
	inject(1,100,ERROR_SUMMARY);
	drain();
	inject(1,5,OK);
	drain();
	inject(1,2000,OK);
	drain();
	assert(ndev.stats.rx_dropped==3);
	/* Valid frames are compared separately from injected failures. */
	/* Stop the refill after three successful allocations. */
	inject(8,1500,OK);
	fail_alloc = 4;
	poll(64);
	assert(q->rx_desc_count==123 && port.oom && port.rx_oom.pending);
	soft = false;
	hard = true;
	assert(poll(0)==0 && port.oom && port.rx_oom.pending);
	hard = false;
	soft = true;
	drain();
	assert(q->rx_desc_count==128 && !port.rx_oom.pending);
	inject(1,1500,OK);
	fail_map = true;
	poll(64);
	assert(port.oom && q->rx_desc_count==127);
	drain();
	assert(q->rx_desc_count==128);
#if defined(R2) || defined(R3)
	inject(1,1514,OK);
	fail_metadata = true;
	drain();
	assert(ndev.stats.rx_dropped==4);
#endif
#ifdef R3
	inject(1,128,OK);
	fail_copy = true;
	drain();
	assert(!fail_copy && ndev.stats.rx_dropped==4);
#endif
	soft = false;
	assert(!mv643xx_eth_change_mtu(&ndev,9500));
	assert(ordinary + pages_out == 129 && q->rx_desc_count == 128 && active_maps == 128);
	inject(1,9514,OK);
	drain();
	/* Last single-page MTU with 32 B initial pad, 256 B shared info. */
	for (int mtu=3772; mtu<=3773; mtu++) {
		assert(!mv643xx_eth_change_mtu(&ndev,mtu));
#if defined(R2) || defined(R3)
		assert(!!q->pool == (mtu==3772));
#endif
		inject(1,mtu+14,OK);
		drain();
	}
	assert(!mv643xx_eth_stop(&ndev));
	assert(ordinary + pages_out == 1 && !active_maps);
	check_payload(held);
	release(held);
	assert(!ordinary && !pages_out && !pools);
	/* Empty ring after initial OOM. Fake timer delivery into poll(). */
	fail_alloc = 1;
	assert(!start(1500) && !q->rx_desc_count);
	assert(port.oom && port.work_rx_refill && port.rx_oom.pending);
	soft = true;
	drain();
	assert(q->rx_desc_count==128 && !port.work_rx_refill && !port.rx_oom.pending);
	soft = false;
	assert(!mv643xx_eth_stop(&ndev));
	setup(1500);
	fail_tx = true;
	fail_alloc = 4;
	/* Existing MTU handler logs reopen failure but returns zero. */
	assert(!mv643xx_eth_change_mtu(&ndev,1499));
	assert(!port.napi.enabled && !port.rx_oom.pending);
	assert(!ordinary && !pages_out && !pools && maps==unmaps);
	fail_tx = false;
	pool_fail = true;
	setup(1500);
	inject(1,64,OK);
	drain();
	assert(!mv643xx_eth_stop(&ndev));
	assert(!ordinary && !pages_out && !pools && maps==unmaps);
	assert(!active_maps);
#endif
	printf("{\"frames\":%u,\"checksum\":%u,\"maps\":%u,\"sync_cpu\":%u,"
	       "\"sync_dev\":%u,\"direct\":%u,\"napi_alloc\":%u}\n",
	       valid_frames,digest,maps,cpu_sync,dev_sync,direct,napi_allocations);
}
