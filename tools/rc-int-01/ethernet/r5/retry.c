// SPDX-License-Identifier: GPL-2.0-or-later
/* Extends the host guards fixture. The device, DMA API and timer are doubles. */
static void zero_budget(void)
{
	unsigned before = maps;
	bool pending = port.rx_oom.pending;

	hard = true;
	soft = false;
	assert(!poll(0));
	assert(port.oom && port.rx_oom.pending == pending && maps == before);
	hard = false;
	soft = true;
}

int main(void)
{
	const unsigned rounds = 4;
	unsigned retries = 0;
	unsigned good = 0, drops = 0;

	g = &port;
	setup(1500);
	soft = true;
	for (unsigned r = 0; r < rounds; r++) {
		/* Two saturated calls. NAPI owns the retry until it completes. */
		for (int half = 0; half < 2; half++) {
			inject(64, 64, OK);
			fail_map = true;
			assert(poll(64) == 64);
			assert(port.oom && !fail_map && !port.rx_oom.pending);
			assert(q->rx_desc_count == (half ? 0 : 64));
			assert(!q->rx_used_desc && active_maps == q->rx_desc_count);
			zero_budget();
		}
		assert(!q->rx_curr_desc);
		/* A short poll must return ownership to the retry timer. */
		for (int i = 0; i < 4; i++) {
			if (i & 1)
				fail_map = true;
			else
				fail_alloc = 1;
			assert(!poll(1));
			assert(!fail_map && !fail_alloc && port.oom && port.work_rx_refill);
			assert(!q->rx_desc_count && !q->rx_used_desc && !active_maps);
			assert(!ordinary && port.rx_oom.pending);
			zero_budget();
			if (r + 1 == rounds && i == 3)
				break;
			fire();
			retries++;
		}
		if (r + 1 == rounds)
			break;
		assert(poll(1) == 1 && q->rx_desc_count == 64);
		assert(poll(1) == 1 && q->rx_desc_count == 128);
		assert(!poll(1) && !port.work_rx_refill && !port.oom);
	}
	assert(delivered == rounds * 128);
	stop();
	assert(!port.rx_oom.pending && !leaked && !q->rx_skb);
	setup(1500);
	assert(!port.oom && !port.work_rx_refill);
	soft = true;
	unsigned size = q->rx_desc_area[0].buf_size;
	unsigned counts[] = {0, 1, 2, 19, 20, size - 1, size, size + 1, UINT16_MAX};
	unsigned bytes = 0;
	for (unsigned i = 0; i < sizeof(counts) / sizeof(counts[0]); i++) {
		unsigned count = counts[i];
		bool valid = count >= 20 && count <= size;

		inject(1, valid ? count - 6 : 0, OK);
		q->rx_desc_area[q->rx_curr_desc].byte_cnt = count;
		drain();
		valid ? good++ : drops++;
		if (count >= 2)
			bytes += count - 2;
		assert(ndev.stats.rx_bytes == rounds * 128 * 68 + bytes);
		assert(delivered == rounds * 128 + good && ndev.stats.rx_dropped == drops);
		assert(!invalid && active_maps == 128);
	}
	stop();
	assert(!leaked && maps == unmaps);
	assert(!contexts && !blocked_irqs && !napi_allocations);
	printf("{\"ring_wraps\":%u,\"timer_fires\":%u,\"valid_lengths\":%u,"
	       "\"rejected_lengths\":%u,\"maps\":%u,\"unmaps\":%u}\n",
	       rounds, retries, good, drops, maps, unmaps);
}
