# SPDX-License-Identifier: GPL-3.0-or-later
"""Read only kernel type metadata. Verify the pinned PC layout used in observer.py."""
import hashlib
from pathlib import Path
import re
import subprocess
from .observer import BTF

EXPECTED = {
    'inet_connection_sock': dict(icsk_rto=1224,icsk_ca_state=1288,icsk_pending=1290),
    'net': dict(ns=192), 'ns_common': dict(inum=88),
    'net_device': dict(ifindex=224,nd_net=264),
    'sk_buff': dict(dev=16,cb=40,len=112,data_len=116,protocol=180,network_header=184,
                    end=192,head=200,data=208),
    'skb_shared_info':dict(gso_segs=6),
    'sock':dict(tcp_retransmit_timer=448),
    'sock_common':dict(skc_daddr=0,skc_rcv_saddr=4,skc_dport=12,skc_num=14,skc_net=48),
    'tcp_skb_cb':dict(seq=0,end_seq=4),
    'tcp_sock':dict(snd_wnd=1484,mss_cache=1488,snd_cwnd=1492,lost_out=1500,
                    sacked_out=1504,tlp_high_seq=1520,retrans_out=1528,snd_ssthresh=1540,
                    snd_nxt=1732,snd_una=1736,srtt_us=1744,packets_out=1748,tlp_retrans=1977.25),
    'timer_list':dict(expires=16)
}


def check():
    path=Path('/sys/kernel/btf/vmlinux')
    if hashlib.sha256(path.read_bytes()).hexdigest()!=BTF:
        raise ValueError('kernel layout changed')
    raw=subprocess.check_output(['/usr/sbin/bpftool','btf','dump','file',path,'format','raw'],text=True)
    types={}
    for line in raw.splitlines():
        if line.startswith('['):
            key=line.split()[0].strip('[]')
            types[key]=(line,[])
        elif line.startswith('\t') and 'bits_offset=' in line:
            types[key][1].append(re.findall("'([^']*)' type_id=(\\d+) bits_offset=(\\d+)",line)[0])

    def fields(key,offset=0):
        for name,child,bits in types[key][1]:
            if name=='(anon)':
                yield from fields(child,offset+int(bits))
            else:
                yield name,(offset+int(bits))/8

    seen=set()
    for key,(line,_) in types.items():
        name=line.split()[2].strip("'")
        if line.split()[1]=='STRUCT' and name in EXPECTED:
            actual=dict(fields(key))
            if name in seen or any(actual.get(k)!=v for k,v in EXPECTED[name].items()):
                raise ValueError(name)
            seen.add(name)
    if seen!=set(EXPECTED):
        raise ValueError('missing type')
    print(BTF,len(seen),sum(map(len,EXPECTED.values())))


if __name__=='__main__':
    check()
