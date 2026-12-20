// SPDX-License-Identifier: GPL-2.0-or-later
static void stop(void)
{
	soft=false;
	assert(!mv643xx_eth_stop(&ndev));
	assert(!active_maps && maps==unmaps && !ordinary);
}

static void clear(void)
{
	assert(!port.napi.enabled && !active_maps && !ordinary && !pages_out);
	port=(struct mv643xx_eth_private){};
	ndev=(struct net_device){};
	leaked=delivered=checksum=invalid=napi_allocations=0;
}

static void fire(void)
{
	assert(port.rx_oom.pending);
	port.rx_oom.pending=false;
	wake=false;
	oom_timer_wrapper(&port.rx_oom);
	assert(wake);
}

int main(void)
{
	g=&port;
	setup(1500);
	const int mtus[]={1500,3772,3773,9500,1500};
	for (int k=0;k<5;k++) {
		int mtu=mtus[k];
		soft=false;
		assert(!mv643xx_eth_change_mtu(&ndev,mtu));
		assert(port.skb_size==ALIGN(mtu+36,8));
		assert(q->rx_desc_count==128 && active_maps==128);
		soft=true;
		inject(1,mtu+14,OK);
		drain();
		for (int i=0;i<128;i++) {
			struct sk_buff *skb=q->rx_buf[i];
			struct rx_desc *d=q->rx_desc_area+i;
			assert(skb->data-skb->head==34);
			assert(d->buf_ptr==(uintptr_t)(skb->head+32));
			assert(d->buf_size==skb->end-skb->head-32);
		}
	}
	assert(delivered==5);
	stop();
	clear();
	fail_map=true;
	assert(!start(1500));
	int bad_map=q->rx_desc_count && q->rx_desc_area[0].buf_ptr==0 &&
		(q->rx_desc_area[0].cmd_sts & BUFFER_OWNED_BY_DMA);
	assert(bad_map==(STAGE<2));
	if (!bad_map) {
		assert(port.oom && !q->rx_desc_count && !q->rx_used_desc);
		fire();
		soft=true;
		drain();
		assert(q->rx_desc_count==128);
	}
	stop();
	clear();
	setup(1500);
	soft=true;
	inject(64,64,OK);
	assert(poll(64)==64 && port.work_rx);
	stop();
	setup(1500);
	int stale_work=!!port.work_rx;
	assert(stale_work==!STAGE);
	stop();
	clear();
	setup(1500);
	assert(!napi_allocations);
	stop();
	unsigned missing=leaked;
	assert(missing==(STAGE<2 ? 128u:0u));
	clear();
	fail_alloc=1;
	assert(!start(1500) && !q->rx_desc_count);
	fire();
	soft=true;
	drain();
	int empty=q->rx_desc_count;
	assert(empty==(STAGE ? 128:0));
	stop();
	clear();
	fail_alloc=4;
	assert(!start(1500) && q->rx_desc_count==3);
	fire();
	soft=true;
	drain();
	int partial=q->rx_desc_count;
	assert(partial==(STAGE ? 128:3));
	stop();
	clear();
	fail_tx=true;
	fail_alloc=4;
	assert(start(1500)==-ENOMEM);
	int stale_timer=port.rx_oom.pending;
	assert(stale_timer==!STAGE && !port.napi.enabled && !ordinary);
	fail_tx=false;
	clear();
	setup(1500);
	inject(8,1500,OK);
	soft=true;
	fail_alloc=4;
	poll(64);
	assert(q->rx_desc_count==123 && port.oom && port.rx_oom.pending);
	hard=true;
	soft=false;
	assert(!poll(0));
	int retry=port.rx_oom.pending;
	assert(retry==!!STAGE);
	hard=false;
	soft=true;
	if (retry) fire();
	drain();
	assert(q->rx_desc_count==128);
	stop();
	clear();
	setup(1500);
	soft=true;
	const unsigned bad[]={1,19,1541};
	for (int i=0;i<3;i++) {
		inject(1,0,OK);
		q->rx_desc_area[q->rx_curr_desc].byte_cnt=bad[i];
		drain();
		if (!i) assert(ndev.stats.rx_bytes==(STAGE<3 ? UINT_MAX:0));
	}
	unsigned attempts=invalid;
	assert(attempts==(STAGE<3 ? 3u:0u));
	assert(ndev.stats.rx_dropped==(STAGE<3 ? 0u:3u));
	inject(1,14,OK);
	drain();
	inject(1,1530,OK);
	drain();
	assert(delivered==2);
	stop();
	clear();
	setup(1500);
	assert(!napi_allocations);
	soft=true;
	link=true;
	port.work_link=1;
	assert(poll(64)==1 && carrier);
	link=false;
	port.work_link=1;
	assert(poll(64)==1 && !carrier && force_count==1);
	link=true;
	port.work_link=1;
	assert(poll(64)==1 && carrier);
	port.work_tx=1;
	contexts=0;
	for (int i=0;i<32;i++) {
		inject(64,i%2 ? 64:1514,OK);
		assert(poll(64)==64 && q->rx_desc_count==128);
		assert(tx_work==64u*(i+1) && delivered==tx_work);
	}
	port.work_tx=0;
	unsigned predicates=contexts;
	assert(predicates==(NET_IP_ALIGN==2 && STAGE==5 ? 2048u :
			     NET_IP_ALIGN==2 && STAGE==6 ? 128u:0u));
	drain();
	unsigned selected=napi_allocations;
	assert(selected==(STAGE>=5 && NET_IP_ALIGN==2 ? 2048u:0u));
	blocked_irqs=true;
	inject(1,90,OK);
	drain();
	blocked_irqs=false;
	soft=false;
	inject(1,90,OK);
	drain();
	assert(napi_allocations==selected && delivered==2050);
	stop();
	printf("{\"bad_dma_publication\":%d,\"residual_maps\":%u,"
	       "\"empty_recovered_slots\":%d,\"partial_recovered_slots\":%d,"
	       "\"timer_after_failed_open\":%d,\"retry_after_zero\":%d,"
	       "\"invalid_put_calls\":%u,\"forced_link_down\":%u,"
	       "\"tx_reclaimed\":%u,\"rx_with_tx\":%u,"
	       "\"napi_refills\":%u,\"checksum\":%u,\"predicates\":%u,"
	       "\"stale_work_on_open\":%d}\n",
	       bad_map,missing,empty,partial,stale_timer,retry,attempts,
	       force_count,tx_work,delivered-2,selected,checksum,predicates,stale_work);
}
