"""Generate F2 relative to both pinned inputs, in a disposable replay directory."""
import difflib
from hashlib import sha256
from pathlib import Path

def source(path, expected):
    data = Path(path).read_bytes()
    if sha256(data).hexdigest() != expected:
        raise ValueError(f'wrong input {path}')
    return data.decode()

h3 = source('H3.c','1898d6741ad3be5a6d1d08d7750cec2e9ea6f0c15a7a70fe94de29a90bcb86dd')
v3 = source('v3.c','335af34b66cb6d292f717a2ed433354f9f4606fdb3e757fb95df3ae73cedbbfe')
s = v3

def change(before, after):
    global s
    if s.count(before) != 1:
        raise ValueError(f'ambiguous replacement {before}')
    s = s.replace(before, after)

change('u64 fill[8], drain[8];','''u64 fill[8], drain[8];
	u64 ie_head, ie_frag, ie_tso;
	u64 ie_normal, ie_forced, ie_missing_skb;
	u64 reclaim_owned, reclaim_empty;
	u32 irq_cause[17], poll_cause[17];''')
change('Its sole writer increments t0_irqs.', 'Hard IRQ writes only t0_irqs and irq_cause.')
change('static struct t0_sample *t0_begin','''/* Each collection counts once. MAIN and EXT are read in sequence,
 * not atomically. Bits: TX_END=1, TX=2, RX=4, LINK/PHY=8.
 * Index 0: empty masked MAIN. Index 16: EXT summary alone,
 * without any enabled detail. The source is not inferred from sampling.
 */
static inline void t0_count_cause(struct net_device *dev, bool from_irq,
				  unsigned int index)
{
	struct t0_bank *b = t0_match(dev);
	u32 *bin;

	if (!b)
		return;
	bin = from_irq ? b->total.irq_cause : b->total.poll_cause;
	WRITE_ONCE(bin[index], READ_ONCE(bin[index]) + 1);
}

static struct t0_sample *t0_begin''')
change('t0-h3-v3','t0-h3-v4')
change('/* Four rows at most, each under 600 bytes on a 4 KiB page. */','''n += scnprintf(buf + n, PAGE_SIZE - n,
		"ie %llu %llu %llu %llu %llu %llu %llu %llu\\n",
		t->ie_head, t->ie_frag, t->ie_tso, t->ie_normal, t->ie_forced,
		t->ie_missing_skb, t->reclaim_owned, t->reclaim_empty);
	n += scnprintf(buf + n, PAGE_SIZE - n, "irq");
	for (j = 0; j < ARRAY_SIZE(t->irq_cause); j++)
		n += scnprintf(buf + n, PAGE_SIZE - n, " %u", t->irq_cause[j]);
	n += scnprintf(buf + n, PAGE_SIZE - n, "\\nnapi");
	for (j = 0; j < ARRAY_SIZE(t->poll_cause); j++)
		n += scnprintf(buf + n, PAGE_SIZE - n, " %u", t->poll_cause[j]);
	n += scnprintf(buf + n, PAGE_SIZE - n, "\\n");
	/* At most two samples, leaving ample room on a 4 KiB page. */''')
change('i < t0_offset + 4','i < t0_offset + 2')

# Count the existing enable sites. Do not fetch command words from DMA memory.
change('''		if (is_last)
			cmd_sts |= TX_ENABLE_INTERRUPT;''','''		if (is_last) {
			cmd_sts |= TX_ENABLE_INTERRUPT;
			T0_ADD(dev, ie_tso, 1);
		}''')
change('''					TX_ENABLE_INTERRUPT;
		} else''','''					TX_ENABLE_INTERRUPT;
			T0_ADD(mp->dev, ie_frag, 1);
		} else''')
change('''		cmd_sts |= ZERO_PADDING | TX_LAST_DESC | TX_ENABLE_INTERRUPT;
''','''		cmd_sts |= ZERO_PADDING | TX_LAST_DESC | TX_ENABLE_INTERRUPT;
		T0_ADD(dev, ie_head, 1);
''')
change('''			if (!force)
				break;
			desc->cmd_sts''','''			if (!force) {
				T0_ADD(mp->dev, reclaim_owned, 1);
				break;
			}
			desc->cmd_sts''')
change('''			if (!WARN_ON(!skb))
				dev_consume_skb_any(skb);''','''#ifdef CONFIG_MV643XX_ETH_T0
			{
				struct t0_bank *b = t0_match(mp->dev);

				if (b) {
					if (force)
						b->total.ie_forced++;
					else
						b->total.ie_normal++;
					b->total.ie_missing_skb += !skb;
				}
			}
#endif
			if (!WARN_ON(!skb))
				dev_consume_skb_any(skb);''')
change('b->total.reclaim_locks++;','b->total.reclaim_locks++;\n\t\t\tb->total.reclaim_empty += !reclaimed;')
change('int mv643xx_eth_collect_events(struct mv643xx_eth_private *mp,\n',
       'int mv643xx_eth_collect_events(struct mv643xx_eth_private *mp,\n\t\t\t\t      bool from_irq,\n')
change('''	if (int_cause == 0)
		return 0;''','''	if (int_cause == 0) {
#ifdef CONFIG_MV643XX_ETH_T0
		t0_count_cause(mp->dev, from_irq, 0);
#endif
		return 0;
	}''')
change('''		mp->work_tx |= int_cause_ext & INT_EXT_TX;
	}
''','''		mp->work_tx |= int_cause_ext & INT_EXT_TX;
	}
#ifdef CONFIG_MV643XX_ETH_T0
	{
		unsigned int bits = ((int_cause & INT_TX_END) ? 1U : 0U) |
			((int_cause_ext & INT_EXT_TX) ? 2U : 0U) |
			((int_cause & INT_RX) ? 4U : 0U) |
			((int_cause_ext & INT_EXT_LINK_PHY) ? 8U : 0U);

		t0_count_cause(mp->dev, from_irq, bits ? bits : 16U);
	}
#endif
''')
change('mv643xx_eth_collect_events(mp, NULL)', 'mv643xx_eth_collect_events(mp, true, NULL)')
change('mv643xx_eth_collect_events(mp, s)', 'mv643xx_eth_collect_events(mp, false, s)')

path = 'drivers/net/ethernet/marvell/mv643xx_eth.c'
for base, name in [(h3, 't0-h3-v4.patch'), (v3, 't0-h3-v3-v4.patch')]:
    Path(name).write_text(''.join(difflib.unified_diff(base.splitlines(True), s.splitlines(True), 'a/'+path, 'b/'+path)))
Path('T0.c').write_text(s)
Path('t0.inc').write_text(s[s.index('#ifdef CONFIG_MV643XX_ETH_T0\n#if defined(CONFIG_SMP)'):s.index('static void txq_maybe_wake(')].rstrip()+'\n')
