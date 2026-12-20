static struct sk_buff *mem01_get_skb(struct mv643xx_eth_private *mp,
				     dma_addr_t *dma, int *size)
{
	struct device *dev = mp->dev->dev.parent;
	struct sk_buff *skb;

@ALLOC@
	if (!skb)
		return NULL;

	*size = skb_end_pointer(skb) - (skb->data - 2);
	*dma = dma_map_single(dev, skb->data - 2, *size, DMA_FROM_DEVICE);
	if (dma_mapping_error(dev, *dma)) {
		dev_kfree_skb_any(skb);
		return NULL;
	}
	return skb;
}

static int rxq_refill(struct rx_queue *rxq, int budget)
{
	struct mv643xx_eth_private *mp = rxq_to_mp(rxq);
	int refilled = 0;

	while (refilled < budget && rxq->rx_desc_count < rxq->rx_ring_size) {
		struct rx_desc *rx_desc;
		dma_addr_t dma;
		void *buf;
		int rx, size;

@REFILL@
		if (!buf) {
			mp->work_rx_refill |= 1 << rxq->index;
			mp->oom = 1;
			return refilled;
		}

		refilled++;
		rxq->rx_desc_count++;
		rx = rxq->rx_used_desc++;
		if (rxq->rx_used_desc == rxq->rx_ring_size)
			rxq->rx_used_desc = 0;

		rx_desc = rxq->rx_desc_area + rx;
		rx_desc->buf_ptr = dma;
		rx_desc->buf_size = size;
		rxq->rx_buf[rx] = buf;
		wmb();
		rx_desc->cmd_sts = BUFFER_OWNED_BY_DMA | RX_ENABLE_INTERRUPT;
		wmb();
	}

	if (refilled < budget)
		mp->work_rx_refill &= ~(1 << rxq->index);

	return refilled;
}
