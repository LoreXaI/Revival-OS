# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a separate, offline-only pair of objects reusing cache90 anchors."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'cache90'))
import overlay as v90
from overlay import once, need, sha


def read(name):
    return (HERE/name).read_text()


def core91(src):
    src = v90.core90(src)
    src = once(src, '#include "../../include/linux/cache90.h"',
               '#include <linux/timex.h>\n#include <linux/sched/clock.h>\n'
               '#include "../../include/linux/cache90.h"')
    mark = 'struct cache90 *cache90_enter('
    src = once(src, mark, read('timing.inc')+'\n'+mark)
    src = once(src, 'WRITE_ONCE(cache90_owner, c);',
               'WRITE_ONCE(cache90_owner, c);\n\tc91_begin(container_of(c, struct c91_turn, base));')
    src = once(src, 'WRITE_ONCE(cache90_owner, NULL);',
               'c91_end(container_of(c, struct c91_turn, base));\n\tWRITE_ONCE(cache90_owner, NULL);')
    # Only the two NAPI page_frag paths. The netdev hardirq cache is separate.
    for ptr in ('nc', '&nc->page'):
        anchor = 'data = page_frag_alloc('+ptr+', len, gfp_mask);'
        i = src.index('nc = this_cpu_ptr(&napi_alloc_cache.page);', src.index('struct sk_buff *__netdev_alloc_skb('))
        src = src[:i]+once(src[i:], anchor, anchor.replace('page_frag_alloc','c91_frag'))
    # Keep timestamp state and stack canary out of stock bulk operations.
    # Both branches execute the identical allocator expression exactly once.
    for op, field, site in [('nc->skb_count = kmem_cache_alloc_bulk(', 'alloc', 'static struct sk_buff *napi_skb_cache_get('),
                            ('kmem_cache_free_bulk(net_hotdata.skbuff_cache, NAPI_SKB_CACHE_HALF,', 'drain',
                             'static void napi_skb_cache_put(')]:
        i = src.index('\t\t'+op)
        end = src.index(';', i)+1
        statement = src[i:end]
        helper = f"""static noinline void c91_{field}(struct napi_alloc_cache *nc)
{{
	struct c91_turn *t = c91_active();
	struct c91_stamp w = {{ 0 }};

	if (t && t->mode == 3)
		c91_start(&w, &t->{field}, 7);
{statement[1:]}
	c91_stop(&w);
}}

"""
        src = src[:i]+f"""		if (unlikely(READ_ONCE(cache90_owner)))
			c91_{field}(nc);
		else
	{statement}"""+src[end:]
        # Both helpers belong to the extracted cache scope in the fixture.
        src = once(src, site, helper+site)
    return src


def driver91(src):
    # Reuse the audited three ring hooks but remove the T0 storage and gate.
    src = v90.driver90(src)
    header = '#include "../../../../include/linux/cache90.h"'
    src = once(src, header+'\n','')
    src = once(src, 'struct mv643xx_eth_private {', header+'\nstruct mv643xx_eth_private {')
    src = once(src, '\tunsigned int t_clk;\n};',
               '\tunsigned int t_clk;\n\tstruct c91_bank cache91;\n};')
    src = once(src, '\n\t\tstruct cache90 reclaim, refill;', '')
    start = src.index('static ssize_t f6_cache90_show(')
    end = src.index('static DEVICE_ATTR(f6_mode', start)
    src = src[:start]+read('controls.inc')+'\n'+src[end:]
    src = once(src, '&dev_attr_f6_cache90.attr,',
               '&dev_attr_f6_cache91.attr,\n\t&dev_attr_f6_cache91_stats.attr,')
    anchor = 'if (READ_ONCE(mp->f6_mode) == mode)\n\t\treturn 0;'
    src = once(src, anchor, anchor+'\n\tif (READ_ONCE(mp->cache91.live))\n\t\treturn -EBUSY;')
    for name, tag, count in [('refill','rx',2), ('reclaim','tx',1)]:
        anchor = 's ? cache90_enter(&b->f6.'+name+','
        need(src.count(anchor) == count, 'poll hook')
        src = src.replace(anchor, 'unlikely(READ_ONCE(mp->cache91.live)) ? '
                          'cache90_enter(&mp->cache91.'+tag+'.base,')
    anchor = '\t\t\ttxq->f6_tx_error = false;'
    src = once(src, anchor, '''			if (unlikely(READ_ONCE(mp->cache91.live)) &&
			    !force && napi_budget > 0 && in_serving_softirq() &&
			    !irqs_disabled() && !in_hardirq()) {
				struct c91_turn *t = &mp->cache91.tx;

				t->tx_missing += !skb;
				t->tx_error += txq->f6_tx_error;
				t->tx_napi += skb && use_napi;
				t->tx_stock += skb && !use_napi;
			}
'''+anchor)
    return src


def build(tree, kbuild, mac89, out):
    need(sha(kbuild/'.config') == 'e6f1dd0846f208efe38330dc95c6bc0ce3b46c450e68a847b108ae424d547d06', 'H3 config')
    need(sha(tree/'include/linux/skbuff.h') == '8ce1a1b8f8261ab4859b01ea2a103c2bf68712f549c818ac4b71d81f86514ddb', 'skbuff.h')
    out.mkdir(mode=0o700)
    header = out/'probe/variant/include/linux/cache90.h'
    header.parent.mkdir(parents=True)
    header.write_text(once((v90.HERE/'cache90.h').read_text(), '#endif', read('extra.h')+'#endif'))
    summary = {'header_sha256':sha(header)}
    for rel, src, modify in [(v90.CORE,tree/v90.CORE,core91),(v90.MAC,mac89,driver91)]:
        need(sha(src)==v90.INPUT[rel], 'input '+rel.name)
        summary[rel.name] = {}
        for profile in ('baseline','probe'):
            folder = out/profile
            if profile=='probe':
                target = out/rel.name
                target.write_text(modify(src.read_text()))
                src = target
            record = v90.tools['compile_one'](folder,kbuild,tree,src,rel,rel==v90.MAC)
            if profile=='baseline':
                need(record['object_sha256']==v90.CONTROL[rel], 'control '+rel.name)
            record.update(v90.info(folder/rel.with_suffix('.o')))
            summary[rel.name][profile] = record
    return summary


if __name__ == '__main__':
    print(json.dumps(build(*(Path(p).resolve() for p in sys.argv[1:])),indent=2))
