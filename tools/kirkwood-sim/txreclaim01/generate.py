"""Produce independent lab diffs against the exact post-patch driver."""
from pathlib import Path
import difflib
import hashlib
import sys

BASE = '8686333b897d10e6ce4a6503f9dad0fc454e607c0fff950aa093466bda5b342a'
DRIVER = 'drivers/net/ethernet/marvell/mv643xx_eth.c'


def change(s, before, after):
    if s.count(before) != 1:
        raise ValueError(before)
    return s.replace(before, after)


def guard(s):
    return change(s, '''		mp->work_tx_end |= ((int_cause & INT_TX_END) >> 19) &
				~(rdlp(mp, TXQ_COMMAND) & 0xff);''',
                  '''		if (int_cause & INT_TX_END)
			mp->work_tx_end |= ((int_cause & INT_TX_END) >> 19) &
					~(rdlp(mp, TXQ_COMMAND) & 0xff);''')


def joint(s):
    # At most ONE bounded quantum before the erratum check.
    s = change(s, '''	__netif_tx_unlock_bh(nq);

	if (reclaimed < budget)''',
                '''	/* No published work can need a restart on a drained ring. */
	if (!force && !txq->tx_desc_count &&
	    txq->tx_used_desc == txq->tx_curr_desc)
		mp->work_tx_end &= ~(1 << txq->index);

	__netif_tx_unlock_bh(nq);

	if (reclaimed < budget)''')
    return change(s, '''		if (mp->work_tx_end & queue_mask) {
			txq_kick(mp->txq + queue);
		} else if (tx_left && (mp->work_tx & queue_mask)) {
			tx_left -= txq_reclaim(mp->txq + queue,
					       min(tx_left, TX_QUANTUM), 0);
			txq_maybe_wake(mp->txq + queue);''',
                  '''		if (tx_left && (mp->work_tx & queue_mask)) {
			tx_left -= txq_reclaim(mp->txq + queue,
					       min(tx_left, TX_QUANTUM), 0);
			if (mp->work_tx_end & queue_mask)
				txq_kick(mp->txq + queue);
			txq_maybe_wake(mp->txq + queue);
		} else if (mp->work_tx_end & queue_mask) {
			txq_kick(mp->txq + queue);''')


def rx(s):
    # UP H3 only. Read a hint, never a descriptor outside the existing lock.
    tag = '	int tx_left = TX_CREDIT;'
    s = change(s,tag,tag+'\n\tbool probed = false;')
    tag = '		} else if (mp->work_rx & queue_mask) {'
    return change(s, tag, tag+'''
			/* One chance before RX, normal DMA checks and credit. */
			if (!IS_ENABLED(CONFIG_SMP) && !probed && tx_left &&
			    mp->txq_count == 1 && !queue) {
				probed = true;
				if (READ_ONCE(mp->txq[0].tx_desc_count)) {
					mp->work_tx |= 1;
					continue;
				}
			}''')


def generate(src, dst):
    data = src.read_bytes()
    if hashlib.sha256(data).hexdigest() != BASE:
        raise ValueError('H3 input mismatch')
    orig = data.decode()
    dst.mkdir()
    for name, result in [('guard',guard(orig)),('joint',joint(orig)),('rx',rx(orig))]:
        diff = difflib.unified_diff(orig.splitlines(True),result.splitlines(True),
                                    'a/'+DRIVER, 'b/'+DRIVER, n=1 if name=='rx' else 3)
        (dst/(name+'.patch')).write_text(''.join(diff))


if __name__ == '__main__':
    generate(*map(Path,sys.argv[1:]))
