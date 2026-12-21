"""Reconstruct the synthetic high-density two-port profile via both decoders."""
from pathlib import Path
from statistics import median
import csv
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from decode_v2 import decode,headers
from poll_decode import capture


def check_stream(tmp, cap, ring):
    exe=Path('test-full').resolve()
    subprocess.run([os.environ['QEMU'],'-cpu','arm926',exe,str(cap),str(ring),'1'],
                   cwd=tmp, check=True, stdout=subprocess.PIPE)
    meta=headers((tmp/'events.txt').read_bytes())
    banks=[]
    assert len(meta)==2
    for i,control in enumerate(meta):
        p=capture((tmp/f'bank{i}.txt').read_text(),(tmp/f'bank{i}.bin').read_bytes(),
                  32768,bool(ring))
        assert p['lost']==0 and p['saved']==p['seen']==28382
        assert p['bank']==i and p['polls'][-1]['poll_id']==28382
        poll_sha=p['stream_sha256']
        del p
        data=(tmp/f'bank{i+2}.bin').read_bytes()
        e=decode(data,control)
        assert control['saved']==min(cap,143051) and control['seen']==143051
        assert control['lost']==max(143051-cap,0) and control['capacity']==cap
        assert not control['stop_on_retransmit'] and not control['trigger']
        assert control['circular']==bool(ring)
        if cap>=143051:
            assert len(e['retransmit_pairs'])==272 and not control['lost']
        banks.append(dict(port=i, poll_sha256=poll_sha, event_sha256=hashlib.sha256(data).hexdigest(),
                          pairs=len(e['retransmit_pairs']),lost=control['lost']))
        del e
    return banks


def main():
    timings={}
    with open(Path(sys.argv[1])/'clock.csv',newline='') as f:
        for cap,ring,duration,clocks,peak,end in (map(int,row) for row in csv.reader(f)):
            assert duration>0 and clocks==2*(28382*5+(143051 if ring else min(cap,143051)))
            assert peak==32768*184*2+cap*32*2 and end==0
            timings.setdefault((cap,ring),[]).append(duration)
    cases=[]
    with tempfile.TemporaryDirectory() as work:
        for cap in (32768,65536,131072,262144):
            for ring in (0,1):
                ticks=timings[cap,ring]
                assert len(ticks)==6
                mid=median(ticks)
                banks=check_stream(Path(work),cap,ring)
                print(cap,ring,banks[0]['lost'],mid,flush=True)
                cases.append(dict(records_per_port=cap, circular=bool(ring),banks=banks,
                    cpu_ns=ticks,median_ns=mid,mad_ns=median(abs(t-mid) for t in ticks)))
    assert len(timings)==8
    Path('full.json').write_text(json.dumps(dict(schema='f25-synthetic-volume-v2',
        ports=2,poll_capacity_each=32768,polls_each=28382,seen_each=143051,
        cases=cases,fit_allowed=False,physical=False),sort_keys=True,indent=2)+'\n')

if __name__=='__main__':
    main()
