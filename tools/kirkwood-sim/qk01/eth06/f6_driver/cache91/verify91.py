# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise both T0 states independently of all cache modes on mock rings."""
import json
import sys
import os
import subprocess as sp
import tempfile
from decode91 import decode
from pathlib import Path
from build91 import once, read, v90, sha, need
from verify import fixture as base_fixture


def fixture(work, output):
    source, parts = base_fixture(work, output)
    header = work/'probe/variant/include/linux/cache90.h'
    need(sha(header)==output['header_sha256'], 'header mismatch')
    parts['cache90'] = header.read_text()
    mac = (work/'mv643xx_eth.c').read_text()
    core = (work/'skbuff.c').read_text()
    helper = core[core.index('static noinline void c91_drain('):core.index('static void napi_skb_cache_put(')]
    parts['kernel'] = once(parts['kernel'], 'static void napi_skb_cache_put(', helper+'static void napi_skb_cache_put(')
    parts['controls'] = (mac[mac.index('static int f6_set('):mac.index('static ssize_t f6_mode_show(')] +
                         mac[mac.index('static int cache90_row('):mac.index('static DEVICE_ATTR(f6_cache91,')])
    mock = (v90.HERE/'fixture.inc').read_text()
    mock = once(mock, 'struct cache90 a = {0}, b = {0};',
                'struct c91_turn x = {0}, y = {0};\n#define a x.base\n#define b y.base')
    mock = once(mock, 'struct cache90 c = {0};','struct c91_turn z = {0};\n#define c z.base')
    mock = once(mock, '#include "kernel.h"', read('mocks.inc')+'\n#include "kernel.h"')
    mock += '\n#undef a\n#undef b\n#undef c\n'+read('exercise.inc')
    source = once(source, '#include "fixture.inc"', mock)
    source = once(source, 'typedef uint64_t u64;', 'typedef unsigned long long u64;')
    source = once(source, 'int ifindex;', 'int ifindex, reg_state; void *priv;')
    source = once(source, 't0_stride = stats;', '''t0_stride = stats;
	assert(!c91_set(&dev,(char[]){'0'+diag},1));
	clock_reads = 0;''')
    source = once(source, 'check_cache();','check_cache();\n\tcheck_controls();\n\tfor (diag=0;diag<=6;diag++)')
    at = source.index('assert(b->f6.reclaim.valid')
    end = source.index('assert(!net.q.locked', at)
    counters = source[at:end].replace('b->f6.reclaim','dev.cache91.tx.base').replace(
        'b->f6.refill','dev.cache91.rx.base').replace('*stats','*(diag!=0)')
    counters = counters[:counters.index('assert(!t0_banks')]
    source = source[:at]+counters+'''assert(!c91_set(&dev,"0",1));
	struct c91_turn *txc = &dev.cache91.tx, *rxc = &dev.cache91.rx;
	assert(txc->tx_napi==512*txfast*(diag!=0));
	assert(txc->tx_error==2*(diag!=0));
	if (diag<=1) assert(!clock_reads);
	if (diag==2) {
		assert(txc->plain.count+txc->special.count==2);
		assert(txc->work[0].consumed+txc->work[1].consumed==32);
		assert(rxc->plain.count+rxc->special.count==1);
	}
	if (diag==3) {
		assert(!!txc->drain.count==txfast);
		assert(!!rxc->alloc.count==r1);
	}
	if (diag>=4) assert(txc->pair.count==5 && rxc->pair.count==4);
	if (diag) {
		char buf[4096];
		struct device d = {&dev};
		net.priv = &dev;
		dev.t_clk = 200000000;
		int used = f6_cache91_stats_show(&d,NULL,buf);
		char after[4096];
		unsigned prior_reads = clock_reads;
		assert(used>0 && !dev.cache91.live);
		r->rx_desc_count--;
		dev.work_rx_refill=1;
		assert(!poll(64) && r->rx_desc_count == RING);
		assert(clock_reads==prior_reads);
		assert(f6_cache91_stats_show(&d,NULL,after)==used && !strcmp(buf,after));
		printf("%s",buf);
	}
	'''+source[end:]
    return source, parts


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
                sp.run([*cc,'-Wall','-Werror','-Wno-unused-variable','-I.',
                        '-O1',f'-DSKB_DMA_REALIGN={align}','probe.c','-o','probe'],cwd=folder,check=True)
                lines = sp.check_output([*run,'./probe'],cwd=folder,timeout=15).splitlines(keepends=True)
                need(lines.pop().strip()==b'8 modes x OFF/ON PASS' and len(lines)==96*21, 'replay')
                for i in range(96):
                    raw = b''.join(lines[21*i:21*i+21])
                    report = decode(raw,17,i%8,1,1+i//16)
                    for tag in ('tx','rx'):
                        arm = report[tag]
                        need(not arm['rejected'] and not any(b['errors'] for b in arm['timing'].values()), 'scope')
                results.append(dict(arch=arch,align=align,selector_count=8,t0_states=2,
                                    cache_states=7,pages_decoded=96,passed=True))
    return results


if __name__ == '__main__':
    print(json.dumps(run(Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text())), indent=2))
