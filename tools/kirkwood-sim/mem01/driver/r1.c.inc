	if (NET_IP_ALIGN == 2 && in_serving_softirq() &&
	    !irqs_disabled() && !in_hardirq()) {
		skb = napi_alloc_skb(&mp->napi, mp->skb_size - 2);
		if (skb && SKB_DMA_REALIGN)
			skb_reserve(skb, SKB_DMA_REALIGN);
	} else {
		skb = netdev_alloc_skb(mp->dev, mp->skb_size);
		if (skb)
			skb_reserve(skb, SKB_DMA_REALIGN + 2);
	}
