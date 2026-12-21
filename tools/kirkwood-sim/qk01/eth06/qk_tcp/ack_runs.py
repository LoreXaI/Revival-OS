# SPDX-License-Identifier: GPL-3.0-or-later
"""QK-W02 and W03: retrospectively locate the final TX run up to the first cut.

From qk01 use python3 -B -m eth06.qk_tcp.ack_runs PATH_TO_ETH06_EVIDENCE
"""
import argparse
import contextlib
import gzip
import io
import json
from itertools import groupby
from pathlib import Path
from statistics import median

from eth06.qk_tcp import verify_limit, verify_edge
from eth06.qk_tcp.verify_window import check

SOURCES = [('qk-window-v1', verify_limit, '5b21bcc3fadd900137b0288b4203af5d3a96091595151794c01666e01d57010a'),
           ('qk-window-v2', verify_edge, '407d53b5a3e56464bae563b871a3f2b9909f34de11d32305a75ab4cfb78a60cd')]
MSS = verify_edge.MSS


def inspect(g, read, w):
    start, stop = read['capture_index']
    stream = [f for f in g[start:stop] if f['service']=='smb']
    first = next(i for i,f in enumerate(stream) if f['direction']=='tx')
    check(first>0 and stream[first-1]['length']==223 and
          all(f['length']==60 for f in stream[:first-1]),'request geometry')
    cut = verify_edge.edge(read,w)
    if cut is None:
        return None
    item = read['short_segments'][0]
    ack, end = item['last_ack_index'], item['frame_index']
    begin = stream[first]['seq']
    check(begin<ack<end and g[ack]['service']=='smb' and g[ack]['direction']=='rx',
          'last ACK not within response')
    inside = g[begin:end+1]
    check(all(f['service']=='smb' and f['seq']==i for i,f in enumerate(inside,begin)),
          'frame continuity')
    groups = [(side,len(list(fs))) for side,fs in groupby(inside,key=lambda f:f['direction'])]
    tx = [n for s,n in groups if s=='tx']
    rx = [n for s,n in groups if s=='rx']
    check(len(tx)>=2 and tx[-1]==end-ack, 'RX after last ACK')
    prefix = MSS*sum(tx[:-1])
    check(prefix==cut['ack_B'] and
          prefix+(tx[-1]-1)*MSS+cut['size_B']==cut['end_B'], 'ACK or segment extent')
    t = [g[i]['t_us'] for i in (begin,ack,ack+1,end)]
    check(t==sorted(t), 'virtual clock order')
    return dict(tx=tx, rx=rx, no_ack_after_index=ack, response_first_index=begin,
                first_cut_index=end, end_B=cut['end_B'], ack_relative_B=prefix,
                space_after_B=cut['space_after_B'], request_ack_relative_B=None,
                # Conditional on ordinary new data respecting fixed peer window W.
                initial_ack_range_B=[tx[0]*MSS-w,0], cut_ack_range_B=[cut['end_B']-w,prefix],
                ack_to_next_tx_us=t[2]-t[1], ack_to_cut_us=t[3]-t[1],
                response_start_to_ack_us=t[1]-t[0])


def summary(g, reads, w):
    rows = [inspect(g,x,w) for x in reads[:-1]]
    check(len(rows)==10 and all(rows[1:]), 'scope reads 2 to 10')
    first, group = rows[0], rows[1:]
    k = w//(2*MSS)
    # Post hoc, fixed W, long skb, assumed no ACK advance for the first 2K.
    residual = w - 2*k*MSS
    predicted = (w if residual>=MSS else w+2*k*MSS) if w%MSS else None
    def span(field):
        values=[x[field] for x in group]
        return [min(values),median(values),max(values)]
    def fixed(field):
        value=group[0][field]
        check(all(x[field]==value for x in group), 'nonuniform '+field)
        return value
    return dict(W_B=w, read1=first, following=dict(
        n=len(group), K=k, residual_B=residual, conditional_end_B=predicted,
        conditional_hits=sum(x['end_B']==predicted for x in group),
        half_window_hits=sum(x['tx'][:2]==[k,k] for x in group),
        tx_runs=fixed('tx'), ack_relative_B=fixed('ack_relative_B'),
        initial_ack_range_B=fixed('initial_ack_range_B'), cut_ack_range_B=fixed('cut_ack_range_B'),
        end_B=fixed('end_B'), space_after_B=fixed('space_after_B'),
        ack_to_next_tx_us=span('ack_to_next_tx_us'), ack_to_cut_us=span('ack_to_cut_us'),
        response_start_to_ack_us=span('response_start_to_ack_us'),
        # Compact join to original frames, one triple per response.
        frame_indices=[[x['response_first_index'],x['no_ack_after_index'],x['first_cut_index']]
                       for x in group]))


def report(root):
    batches = {}
    seen=set()
    for version, module, pin in SOURCES:
        path=root/version
        data=path/'window.json.gz'
        check(verify_limit.digest(data)==pin,'capture hash')
        sample=json.loads(gzip.decompress(data.read_bytes()))
        with contextlib.redirect_stdout(io.StringIO()):
            checked=module.review(path/'plan.json',sample)
        check(checked==json.loads((path/'summary.json').read_bytes()),'original review')
        arms={}
        for tag,d in sample.items():
            r=d['result']
            check(r['pcap_sha256'] not in seen,'duplicate input')
            seen.add(r['pcap_sha256'])
            arms[tag]=summary(d['geometry'],r['reads'],d['link']['advertised_B'])
        batches[version]=dict(source_sha256=pin,arms=arms)
    return dict(schema='qk-ack-01',source_kind='emulated',new_acquisitions=0,
                fit_allowed=False, retrospective=True, clock='QEMU virtual us',
                ranges='time min,median,max; ACK min,max conditional on fixed W and regular data',
                indices='first TX, preceding ACK, first internal short TX', batches=batches)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    print(json.dumps(report(cli.parse_args().root),sort_keys=True,separators=(',',':')))
