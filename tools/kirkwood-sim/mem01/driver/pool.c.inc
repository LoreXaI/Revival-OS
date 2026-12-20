/* MEM-01. One pool per queue and one page per descriptor.
 * Never reinterpret an existing slot if a fresh allocation fails.
 */
#ifndef MEM01_POOL_SIZE
#define MEM01_POOL_SIZE 128
#endif

#define MEM01_PAD (NET_SKB_PAD + SKB_DMA_REALIGN)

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
		.offset = MEM01_PAD,
		.max_len = ALIGN(mp->skb_size - SKB_DMA_REALIGN, SMP_CACHE_BYTES),
#ifndef MEM01_TRANSIENT
		.flags = PP_FLAG_DMA_MAP | PP_FLAG_DMA_SYNC_DEV,
#endif
	};

	BUILD_BUG_ON(MEM01_POOL_SIZE < 8 || MEM01_POOL_SIZE > 512);
	rxq->pool = NULL;
	if (params.offset + params.max_len > SKB_WITH_OVERHEAD(PAGE_SIZE))
		return;

	rxq->pool = page_pool_create(&params);
	if (IS_ERR(rxq->pool)) {
		netdev_warn(mp->dev, "RX%d pool unavailable, using SKBs\n",
			    rxq->index);
		rxq->pool = NULL;
	}
}

static struct page *mem01_get_page(struct rx_queue *rxq,
				   dma_addr_t *dma, int *size)
{
	struct page_pool *pool = rxq->pool;
	struct page *page = page_pool_dev_alloc_pages(pool);

	if (!page)
		return NULL;
	*size = pool->p.max_len;
#ifdef MEM01_TRANSIENT
	*dma = dma_map_page(pool->p.dev, page, MEM01_PAD, *size,
			    DMA_FROM_DEVICE);
	if (dma_mapping_error(pool->p.dev, *dma)) {
		page_pool_put_full_page(pool, page, false);
		return NULL;
	}
#else
	*dma = page_pool_get_dma_addr(page) + MEM01_PAD;
#endif
	return page;
}

static void mem01_take_page(struct rx_queue *rxq, struct page *page,
			    struct rx_desc *desc)
{
#ifdef MEM01_TRANSIENT
	dma_unmap_page(rxq->pool->p.dev, desc->buf_ptr, desc->buf_size,
		       DMA_FROM_DEVICE);
#else
	page_pool_dma_sync_for_cpu(rxq->pool, page, 0, rxq->pool->p.max_len);
#endif
}

static struct sk_buff *mem01_build(struct rx_queue *rxq, struct page *page,
				   unsigned int frame)
{
	struct mv643xx_eth_private *mp = rxq_to_mp(rxq);
	bool local = in_serving_softirq() && !irqs_disabled() && !in_hardirq();
	struct sk_buff *skb;

@COPY@
	skb = local ? napi_build_skb(page_address(page), PAGE_SIZE) :
		      build_skb(page_address(page), PAGE_SIZE);
	if (!skb) {
		page_pool_put_full_page(rxq->pool, page, local);
		return NULL;
	}
	skb_reserve(skb, MEM01_PAD + 2);
	skb->dev = mp->dev;
	skb_mark_for_recycle(skb);
	return skb;
}
