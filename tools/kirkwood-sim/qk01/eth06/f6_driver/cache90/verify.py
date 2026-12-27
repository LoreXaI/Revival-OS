# SPDX-License-Identifier: GPL-3.0-or-later
"""Combine extracted cache and driver code in the F6 ring fixture."""
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile

from overlay import HERE, need, once, sha
sys.path.insert(0,str(HERE.parent))
from replay import sections


def extract(core):
    def part(first, last):
        a = core.index(first)
        return core[a:core.index(last,a)]
    return (part('#if defined(CONFIG_SMP) || defined(CONFIG_PREEMPT_RT)', 'static inline void __finalize_skb_around')
            + part('static void napi_skb_cache_put(', 'void __napi_kfree_skb(')
            + part('void napi_consume_skb(', 'EXPORT_SYMBOL(napi_consume_skb);'))


def fixture(work, output):
    mac = work/'mv643xx_eth.c'
    core = work/'skbuff.c'
    for f in (mac,core):
        need(sha(f)==output[f.name]['probe']['source_sha256'],'source mismatch')
    source = (HERE.parent/'replay.c').read_text()
    source = once(source,'struct sk_buff { unsigned char', 'struct sk_buff { unsigned fclone; unsigned char')
    source = once(source,'#define netdev_alloc_skb', '''#define unlikely(x) (x)
static void dev_consume_skb_any(struct sk_buff *s);
#include "fixture.inc"
#define netdev_alloc_skb''')
    source = once(source,'fast += r1;', '''fast += r1;
	if (r1 && !alloc_fault)
		assert(napi_skb_cache_get());''')
    source = once(source,'static void napi_consume_skb(', 'static void mock_tx(')
    source = once(source,'budget_seen = n;', 'budget_seen = n;\n\tnapi_consume_skb(s,n);')
    source = once(source,'#include "data.h"', '#define napi_consume_skb mock_tx\n#include "data.h"')
    source = once(source,'memset(t0_banks,', 'napi_alloc_cache.skb_count = 0;\n\tmemset(t0_banks,')
    source = once(source,'assert(fast == r1*256', '''assert(!cache90_demand_rx(&dev,0,64));
	r->rx_desc_count -= 18;
	assert(!cache90_demand_rx(&dev,0,0));
	assert(cache90_demand_rx(&dev,0,3) == r1*3);
	assert(cache90_demand_rx(&dev,0,64) == r1*16);
	r->rx_desc_count += 17;
	assert(cache90_demand_rx(&dev,0,64) == r1);
	r->rx_desc_count++;
	assert(fast == r1*256''')
    source = once(source,'assert(!net.q.locked', '''assert(!napi_alloc_cache.bh_lock && !cache90_owner);
	assert(b->f6.reclaim.valid==33*stats && b->f6.refill.valid==23*stats);
	assert(b->f6.reclaim.puts==512*txfast*stats && b->f6.refill.gets==258*r1*stats);
	assert(!b->f6.reclaim.opportunities);
	assert(b->f6.refill.opportunities==19*stats*r1);
	assert(b->f6.refill.shortfall==18*stats*r1);
	assert(b->f6.refill.opportunity_bulk==17*stats*r1);
	assert(b->f6.refill.shortfall_bulk==17*stats*r1);
	assert(!b->f6.reclaim.rejected && !b->f6.refill.rejected);
	assert(!t0_banks[0].f6.refill.valid && !t0_banks[0].f6.reclaim.valid);
	assert(!net.q.locked''')
    source = once(source,'for (stats=0;', 'check_cache();\n\tfor (stats=0;')
    return source, dict(**sections(mac.read_text().replace('../../../../include/linux/cache90.h','cache90.h')),
                        kernel=extract(core.read_text()))


def run(work, output):
    source, parts = fixture(work,output)
    results = []
    with tempfile.TemporaryDirectory(dir=work) as folder:
        (Path(folder)/'probe.c').write_text(source)
        for k, body in parts.items():
            (Path(folder)/(k+'.h')).write_text(body)
        for align in (0,16):
            for arch,cc,run in [('host',['cc','-no-pie','-fsanitize=address,undefined','-fno-sanitize-recover=all'],[]),
                                ('arm926',[os.environ['CC'],'-static'],[os.environ['QEMU'],'-cpu','arm926'])]:
                sp.run([*cc,'-Wall','-Werror','-Wno-unused-variable','-I.', '-I'+str(HERE),
                        '-O1',f'-DSKB_DMA_REALIGN={align}','probe.c','-o','probe'],cwd=folder,check=True)
                result = sp.check_output([*run,'./probe'],cwd=folder,timeout=15,text=True).strip()
                need(result=='8 modes x OFF/ON PASS','replay result')
                results.append(dict(arch=arch,align=align,output=result))
    return results


if __name__=='__main__':
    print(json.dumps(run(Path(sys.argv[1]),json.loads(Path(sys.argv[2]).read_text())),indent=2))
