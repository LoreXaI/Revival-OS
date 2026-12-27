"""Generate the private F6 driver from the exact H3 T0/F25 v2 C source."""
from hashlib import sha256
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
BASE = '65ccd2cbd5bde7b9ae17bfcb160a3482a218e1ab2769b0f8648091bee2a9726b'


def derive(src):
    if sha256(src).hexdigest() != BASE:
        raise ValueError('wrong H3 T0/F25 input')
    text = src.decode()

    def change(before, after, count=1):
        nonlocal text
        if text.count(before) != count:
            raise ValueError(before)
        text = text.replace(before, after)

    change('struct sk_buff_head tx_skb;', '''struct sk_buff_head tx_skb;
	bool f6_tx_error;''')
    change('int port_num;', '''int port_num;
	unsigned int f6_mode;''')
    change('struct t0_sample slots[256];', '''struct t0_sample slots[256];
	struct {
		u64 r1_calls, r1_ok, tx_calls, suppressed;
	} f6;''')
    change('b->seen = b->lost = 0;', '''b->seen = b->lost = 0;
			memset(&b->f6, 0, sizeof(b->f6));''')
    anchor = 'module_param_cb(t0_capture, &t0_ops, NULL, 0600);'
    change(anchor, anchor+'\n\n'+(HERE/'f6.inc').read_text()+'\n'+(HERE/'f6_counts.inc').read_text())
    change('err = register_netdev(dev);', '''dev->sysfs_groups[0] = &f6_group;
	err = register_netdev(dev);''')

    # H3 maps the dummy bytes before reserving them, unlike MEM-01 R1.
    change('rxq_refill(struct rx_queue *rxq, int budget)',
           'rxq_refill(struct rx_queue *rxq, int budget, bool poll)')
    change('min(credit, REFILL_QUANTUM));','min(credit, REFILL_QUANTUM), true);')
    change('rxq_refill(mp->rxq + i, INT_MAX);','rxq_refill(mp->rxq + i, INT_MAX, false);')
    change('''		skb = netdev_alloc_skb(mp->dev, mp->skb_size);''', '''		bool r1 = poll && (READ_ONCE(mp->f6_mode) & F6_RX) &&
			  NET_IP_ALIGN == 2 && in_serving_softirq() &&
			  !irqs_disabled() && !in_hardirq();
		struct t0_bank *witness = r1 ? t0_match(mp->dev) : NULL;

		if (r1) {
			if (witness)
				witness->f6.r1_calls++;
			skb = napi_alloc_skb(&mp->napi, mp->skb_size - 2);
			if (skb) {
				/* Restore H3 start and tail before DMA mapping.
				 * Hardware inserts the dummy bytes itself.
				 */
				__skb_push(skb, 2);
				__skb_trim(skb, 0);
			}
		} else {
			skb = netdev_alloc_skb(mp->dev, mp->skb_size);
		}''')
    change('T0_ADD(mp->dev, rx_map_ok, 1);','''T0_ADD(mp->dev, rx_map_ok, 1);
		if (witness)
			witness->f6.r1_ok++;''')

    # Preserve the original poll budget independently of TX descriptor credits.
    change('txq_reclaim(struct tx_queue *txq, int budget, int force)',
           '''txq_reclaim(struct tx_queue *txq, int budget, int force,
		       int napi_budget)''')
    change('txq_reclaim(txq, txq->tx_ring_size, 1);',
           'txq_reclaim(txq, txq->tx_ring_size, 1, 0);', 2)
    change('min(tx_left, TX_QUANTUM), 0);', 'min(tx_left, TX_QUANTUM), 0, budget);')
    change('txq->tx_desc_count = 0;', '''txq->tx_desc_count = 0;
	txq->f6_tx_error = false;''')
    change('''		if (cmd_sts & TX_ENABLE_INTERRUPT) {
			struct sk_buff *skb = __skb_dequeue(&txq->tx_skb);''','''		/* Preserve errors spanning descriptors and reclaim turns. */
		if (cmd_sts & ERROR_SUMMARY)
			txq->f6_tx_error = true;
		if (cmd_sts & TX_ENABLE_INTERRUPT) {
			struct sk_buff *skb = __skb_dequeue(&txq->tx_skb);
			bool use_napi = !force && !txq->f6_tx_error &&
					napi_budget > 0 &&
					(READ_ONCE(mp->f6_mode) & F6_TX) &&
					in_serving_softirq() &&
					!irqs_disabled() && !in_hardirq();

			txq->f6_tx_error = false;''')
    change('b->total.ie_missing_skb += !skb;', '''b->total.ie_missing_skb += !skb;
					if (skb && use_napi)
						b->f6.tx_calls++;''')
    change('''			if (!WARN_ON(!skb))
				dev_consume_skb_any(skb);''','''			if (!WARN_ON(!skb)) {
				if (use_napi)
					napi_consume_skb(skb, napi_budget);
				else
					dev_consume_skb_any(skb);
			}''')

    # No mp or napi access beyond completion, even if the core denied it.
    change('u32 mask = mp->int_mask;', '''u32 mask = mp->int_mask;
		bool conditional = READ_ONCE(mp->f6_mode) & F6_ARM;''')
    change('''		writel(mask, base + INT_MASK);
		if (s)
			s->write = ktime_get_ns();''','''		if (accepted || !conditional) {
			writel(mask, base + INT_MASK);
			if (s)
				s->write = ktime_get_ns();
		} else if (b) {
			b->f6.suppressed++;
		}''')
    return text


if __name__ == '__main__':
    with Path(sys.argv[2]).open('x') as out:
        out.write(derive(Path(sys.argv[1]).read_bytes()))
