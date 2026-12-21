# SPDX-License-Identifier: GPL-3.0-or-later
"""Check configured and linked H3 capabilities against the reference archive."""
import json
import os
from pathlib import Path
from objects import sha,require

def check():
    build=Path(os.environ['BUILD'])
    h3=Path(os.environ['H3DIR'])
    tree=Path(os.environ['TREE'])
    receipt=json.loads((h3/'receipt.json').read_text())
    require(sha(h3/'receipt.json')=='d19096461b3e37d7509eaa037e416b0797cc1f1315d47efd10e2188d09a61acc','receipt')
    require(sha(h3/'.config')==sha(build/'.config')=='e6f1dd0846f208efe38330dc95c6bc0ce3b46c450e68a847b108ae424d547d06','configuration')
    require(sha(h3/'System.map')=='9d247ebcce43ba848fceca1590e342a5c7457aa019a757ee4c2d3601bb223136','symbols')
    require(sha(h3/'Module.symvers')==receipt['exports'],'exports')
    cfg=dict(line.strip().split('=',1) for line in (h3/'.config').read_text().splitlines() if line.startswith('CONFIG_'))
    flags='SMP PREEMPT_NONE HZ HIGH_RES_TIMERS PRINTK TRACEPOINTS TRACING EVENT_TRACING FTRACE FUNCTION_TRACER KPROBES DEBUG_FS PERF_EVENTS BPF BPF_SYSCALL BPF_JIT NETFILTER INET_DIAG INET_TCP_DIAG PROC_FS SYSFS MODULES MODVERSIONS'.split()
    config={k:cfg.get('CONFIG_'+k,'n') for k in flags}
    exports={r[1]:r[3] for r in map(str.split,(h3/'Module.symvers').read_text().splitlines()) if r[2]=='vmlinux'}
    symbols={r[2] for r in map(str.split,(h3/'System.map').read_text().splitlines()) if len(r)==3}
    names='__tcp_retransmit_skb tcp_retransmit_skb __tracepoint_tcp_retransmit_skb tcp_get_info ktime_get net_enable_timestamp __skb_tstamp_tx ethtool_op_get_ts_info _printk'.split()
    sources=['net/ipv4/tcp.c','net/ipv4/tcp_output.c','include/net/tcp.h','include/linux/skbuff.h','net/core/sock.c','include/uapi/linux/tcp.h']
    return dict(schema='h3-f25-capabilities-v1',config=config,
        archive_sha256={k:sha(h3/k) for k in ('.config','System.map','Module.symvers')},
        symbols={k:dict(present=k in symbols,export=exports.get(k)) for k in names},
        source_sha256={k:sha(tree/k) for k in sources})
if __name__=='__main__':
    print(json.dumps(check(),sort_keys=True,indent=2))
