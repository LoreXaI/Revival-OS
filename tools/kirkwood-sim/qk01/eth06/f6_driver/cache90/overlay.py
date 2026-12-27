# SPDX-License-Identifier: GPL-3.0-or-later
"""Isolated H3 diagnostic experiment. Never install, activate or contact NAS."""
import json
from pathlib import Path
import runpy
import subprocess as sp
import sys

HERE = Path(__file__).resolve().parent
tools = runpy.run_path(str(HERE.parents[1] / 'f25/build-v2/objects.py'))
sha, need = tools['sha'], tools['require']
MAC, CORE = tools['DRIVER'], Path('net/core/skbuff.c')
INPUT = {MAC:'0e052cbe9cb5cef073ba98f3fb8c7ba03979040399ed58e770238565415b5ed0',
         CORE:'3c9d9048d66ca045bb58221ecedce096650f7fe73d2a3197dd5dc655b27ebbaa'}
CONTROL = {MAC:'b35bb74bf6527d2b70b0184b096425360e21f3d6918d191790eb44897651da05',
           CORE:'8600a9a61ffdb31bd539edc0c29ccba1bed2b64254abb025b46e60ed768a0573'}


def once(src, old, new):
    need(src.count(old)==1, 'source anchor '+old[:60])
    return src.replace(old,new)


def core90(src):
    start = 'static struct sk_buff *napi_skb_cache_get(void)'
    src = once(src,start,'#include "../../include/linux/cache90.h"\n'+
               (HERE/'scope.inc').read_text()+'\n'+start)
    bulk = '\t\tif (unlikely(!nc->skb_count)) {'
    src = once(src,bulk,'''		CACHE90_ADD(batches, 1);
		CACHE90_ADD(heads, nc->skb_count);
		CACHE90_ADD(failed, !nc->skb_count);
'''+bulk)
    for mark, field in [('skb = nc->skb_cache[--nc->skb_count];','gets'),
                        ('nc->skb_cache[nc->skb_count++] = skb;', 'puts'),
                        ('\tnc->skb_count = NAPI_SKB_CACHE_HALF;', 'flushes')]:
        src = once(src, mark, mark+'\n'+ ('\t\t' if field=='flushes' else '\t')+
                   'CACHE90_ADD('+field+', 1);')
    a = src.index('static void napi_skb_cache_put(')
    z = src.index('EXPORT_SYMBOL(napi_consume_skb);',a)
    body = src[a:z]
    for guard,field in [('!kasan_mempool_poison_object(skb)','poison'),
                        ('!skb_unref(skb)','referenced')]:
        cond = 'if ('+guard+')'
        body = once(body,cond+'\n\t\treturn;',cond+' {\n\t\tCACHE90_ADD('+field+
                    ', 1);\n\t\treturn;\n\t}')
    cond = 'if (skb->fclone != SKB_FCLONE_UNAVAILABLE) {'
    return src[:a]+once(body,cond,cond+'\n\t\tCACHE90_ADD(fclone, 1);')+src[z:]


def driver90(src):
    src = once(src,'struct t0_bank {','#include "../../../../include/linux/cache90.h"\nstruct t0_bank {')
    field = 'u64 r1_calls, r1_ok, tx_calls, suppressed;'
    src = once(src,field,field+'\n\t\tstruct cache90 reclaim, refill;')
    # Reuse f6_stats permissions, read locking and generation ownership.
    a = src.index('static ssize_t f6_stats_show(')
    z = src.index('static DEVICE_ATTR(f6_mode',a)
    output = src[a:z].replace('f6_stats_show','f6_cache90_show')
    start = output.index('\t\tret = sysfs_emit(')
    output = output[:start]+'''		ret = sysfs_emit(buf, "cache90-v2 %d %u %u %u\\n",
				 b->target, READ_ONCE(mp->f6_mode), t0_period, b->used);
		ret += cache90_row(buf, ret, "reclaim", &b->f6.reclaim);
		ret += cache90_row(buf, ret, "refill", &b->f6.refill);
'''+output[output.index('\t\tbreak;',start):]
    src = src[:z]+(HERE/'stats.inc').read_text()+'\n'+output+'''static DEVICE_ATTR(f6_cache90, 0400, f6_cache90_show, NULL);
'''+src[z:]
    src = once(src,'&dev_attr_f6_stats.attr,','&dev_attr_f6_stats.attr,\n\t&dev_attr_f6_cache90.attr,')
    # H3 has one NAPI RX refill quantum, regardless of the remaining TX budget.
    anchor = 'return done + !!mp->oom;\n}'
    need(src.count('enum { REFILL_QUANTUM = 16 };')==1,'refill quantum')
    src = once(src,anchor,anchor+'''

static unsigned int cache90_demand_rx(struct mv643xx_eth_private *mp,
				      int queue, int credit)
{
	struct rx_queue *rxq = mp->rxq + queue;
	int holes = rxq->rx_ring_size - rxq->rx_desc_count;

	/* Called only at the two NAPI refill sites. The scope rejects
	 * invalid contexts before recording the opportunity. No prediction
	 * based on the number of successful allocations after the turn.
	 */
	if (credit <= 0 || holes <= 0 || mp->oom || NET_IP_ALIGN != 2 ||
	    !(READ_ONCE(mp->f6_mode) & F6_RX))
		return 0;
	return min(credit, min(16, holes));
}''')
    # Three exact call sites. Do not wrap initial refill, timer or forced TX.
    for field, lhs, indent in [('reclaim','tx_left -= txq_reclaim(',3),
                               ('refill','refill_left -= mv643xx_eth_refill_turn(',3),
                               ('refill','refill_left -= mv643xx_eth_refill_turn(',2)]:
        pad = '\t'*indent
        i = src.index('\n'+pad+lhs)+1
        j = src.index(';',i)+1
        expr = src[i:j]
        demand = ' 0' if field=='reclaim' else ('\n'+pad+'\t\tcache90_demand_rx(mp, queue, refill_left)')
        src = src[:i]+pad+'{\n'+pad+'\tstruct cache90 *cs = s ? cache90_enter(&b->f6.'+field+','+demand+') : NULL;\n\n'+ '\n'.join('\t'+line for line in expr.splitlines())+'\n'+pad+'\tif (cs)\n'+pad+'\t\tcache90_leave(cs);\n'+pad+'}'+src[j:]
    need(src.count('cache90_enter(')==3,'poll hooks')
    return src


def info(obj):
    lines = sp.check_output(['size',obj],text=True).splitlines()
    result = dict(zip(('text_B','data_B','bss_B'),map(int,lines[-1].split()[:3])))
    result['frames_B'] = {s[0].split(':')[-1]:int(s[1]) for line in obj.with_suffix('.su').read_text().splitlines()
                          if (s:=line.split()) and s[0].split(':')[-1] in
                          ('t0_poll_body','napi_consume_skb','napi_skb_cache_get','cache90_enter','cache90_leave')}
    return result


def build(tree,kbuild,mac89,out):
    need(sha(kbuild/'.config')=='e6f1dd0846f208efe38330dc95c6bc0ce3b46c450e68a847b108ae424d547d06','config')
    need(sha(tree/'include/linux/skbuff.h')=='8ce1a1b8f8261ab4859b01ea2a103c2bf68712f549c818ac4b71d81f86514ddb','skbuff.h')
    out.mkdir(mode=0o700)
    header = out/'probe/variant/include/linux/cache90.h'
    header.parent.mkdir(parents=True)
    header.write_bytes((HERE/'cache90.h').read_bytes())
    summary = {'header_sha256':sha(header)}
    for rel,src,modify in [(CORE,tree/CORE,core90),(MAC,mac89,driver90)]:
        need(sha(src)==INPUT[rel], 'input '+rel.name)
        summary[rel.name] = {}
        for profile in ('baseline','probe'):
            folder = out/profile
            if profile=='probe':
                target = out/rel.name
                target.write_text(modify(src.read_text()))
                src = target
            record = tools['compile_one'](folder,kbuild,tree,src,rel,rel==MAC)
            if profile=='baseline':
                need(record['object_sha256']==CONTROL[rel], 'control '+rel.name)
            record.update(info(folder/rel.with_suffix('.o')))
            summary[rel.name][profile] = record
    return summary


if __name__=='__main__':
    print(json.dumps(build(*(Path(p).resolve() for p in sys.argv[1:])),indent=2))
