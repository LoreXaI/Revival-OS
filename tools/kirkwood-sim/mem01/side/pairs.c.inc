/* MEM-01. Two fragments per lowmem page. The slot holds the fragment VA. */
#if defined(MEM01_TRANSIENT) || defined(CONFIG_MV643XX_ETH_MEM_T0)
#error "MEM-01 pairs require persistent DMA and fragment-aware telemetry"
#endif
#ifndef MEM01_POOL_SIZE
#define MEM01_POOL_SIZE 128
#endif

#define MEM01_PAD 32
#define MEM01_FRAG 2048
#define MEM01_RX_SIZE 1536

static void mem01_pool_init(struct rx_queue *rxq)
{
	struct mv643xx_eth_private *mp = rxq_to_mp(rxq);
	struct page_pool_params params = {
		.order = 0,
		.pool_size = MEM01_POOL_SIZE,
		.nid = NUMA_NO_NODE,
		.dev = mp->dev->dev.parent,
		.netdev = mp->dev,
		.queue_idx = rxq->index,
		.dma_dir = DMA_FROM_DEVICE,
		.offset = 0,
		.max_len = PAGE_SIZE,
		.flags = PP_FLAG_DMA_MAP | PP_FLAG_DMA_SYNC_DEV,
	};

	BUILD_BUG_ON(MEM01_POOL_SIZE < 8 || MEM01_POOL_SIZE > 512);
	rxq->pool = NULL;
	if (PAGE_SIZE != 2 * MEM01_FRAG || NET_IP_ALIGN != 2 ||
	    NET_SKB_PAD != MEM01_PAD || SMP_CACHE_BYTES != MEM01_PAD ||
	    dma_get_cache_alignment() > MEM01_PAD || SKB_DMA_REALIGN ||
	    mp->dev->mtu != 1500 || mp->skb_size != MEM01_RX_SIZE ||
	    MEM01_PAD + MEM01_RX_SIZE > SKB_WITH_OVERHEAD(MEM01_FRAG))
		return;

	rxq->pool = page_pool_create(&params);
	if (IS_ERR(rxq->pool)) {
		netdev_warn(mp->dev, "RX%d pool unavailable, using SKBs\n",
			    rxq->index);
		rxq->pool = NULL;
	}
}

static void *mem01_get_frag(struct rx_queue *rxq, dma_addr_t *dma, int *size)
{
	struct page_pool *pool = rxq->pool;
	unsigned int offset;
	struct page *page;

	page = page_pool_alloc_frag(pool, &offset, MEM01_FRAG,
				    GFP_ATOMIC | __GFP_NOWARN);
	if (!page)
		return NULL;
	if (unlikely(offset != 0 && offset != MEM01_FRAG)) {
		page_pool_put_full_page(pool, page, false);
		return NULL;
	}
	*size = MEM01_RX_SIZE;
	*dma = page_pool_get_dma_addr(page) + offset + MEM01_PAD;
	return page_address(page) + offset;
}

static void mem01_take_frag(struct rx_queue *rxq, void *buf)
{
	/* Acquire the complete half including the future skb_shared_info.
	 * No access to its neighbour until that descriptor is ours as well.
	 */
	page_pool_dma_sync_for_cpu(rxq->pool, virt_to_page(buf),
				   offset_in_page(buf), MEM01_FRAG);
}

static struct sk_buff *mem01_build(struct rx_queue *rxq, void *buf,
				   unsigned int frame)
{
	struct mv643xx_eth_private *mp = rxq_to_mp(rxq);
	struct page *page = virt_to_page(buf);
	bool local = in_serving_softirq() && !irqs_disabled() && !in_hardirq();
	struct sk_buff *skb;

@COPY@
	skb = local ? napi_build_skb(buf, MEM01_FRAG) :
		      build_skb(buf, MEM01_FRAG);
	if (!skb) {
		page_pool_put_full_page(rxq->pool, page, local);
		return NULL;
	}
	skb_reserve(skb, MEM01_PAD + 2);
	skb->dev = mp->dev;
	skb_mark_for_recycle(skb);
	return skb;
}
