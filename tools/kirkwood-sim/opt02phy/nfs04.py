# SPDX-License-Identifier: GPL-3.0-or-later
"""Test frozen OPT-02-PHY predictions 1 and 2. RAM only, no NAS or control."""
from hashlib import sha256
import json
from pathlib import Path
import sys

ORDER = [64,256,512,512,256,64]
MIB = 1048576


def require(ok):
    if not ok:
        raise ValueError('NFS-04 invariant')


def read(name, pin):
    data = (Path(sys.argv[1])/name).read_bytes()
    require(sha256(data).hexdigest()==pin)
    return json.loads(data)


def frame(s):
    v = [line.split() for line in s.splitlines()]
    cpu, = [list(map(int,r[1:9])) for r in v if r[0]=='cpu']
    return [sum(cpu)-cpu[3]-cpu[4],cpu[6]]


def reduce_arm(sample, n, k):
    require(sample['arm']==n)
    c = sample['client']
    require(c[-1]['event']=='session_complete' and c[-2]['event']=='session_mount_released')
    require(all(x['returncode']==0 and x['reaped'] and not x['timeout'] and not x['interrupted']
                for x in c if x['event']=='session_stage_end'))
    require(c[8]['sha256']==sample['read_sha256'])
    require(c[18]['sha256']==sample['server_sha256']==sample['write_sha256'])
    block = k*1024
    for i in (3,13):
        require(c[i]['geometry']==dict(rsize=block,wsize=block))
        require(c[i+6]['interval']=='transfer' and c[i+7]['interval']=='verification')
        for d in c[i+6:i+8]:
            for op in d['operations'].values():
                require(not any(op.get(f,0) for f in ('errors','extra_transmissions','major_timeouts')))
    require(c[5]['size']==32*MIB and c[15]['size']==MIB+37)
    nr = c[9]['operations']['READ']['operations']
    nw = c[19]['operations']['WRITE']['operations']
    require(nr*block==32*MIB and nw==1+MIB//block)
    require(c[19]['operations']['COMMIT']['operations']==1)
    r = c[5]['timing']['delivery_ns']
    require(len(r)==32 and r[0]>0)
    gaps = [b-a for a,b in zip(r,r[1:])]
    require(min(gaps)>0)
    w = c[15]['timing']
    start,end = w['fsync_ns']
    require(w['fsync_completed'] and w['start_ns']+w['delivery_ns'][-1]<=start<end)
    a,b = map(frame,sample['frames'])
    return dict(kib=k, read_ops=nr, write_ops=nw, read_per_MiB=nr/32,
                first_ns=r[0], complete_ns=r[-1], MiB_s=32e9/r[-1],
                rest_MiB_s=31e9/(r[-1]-r[0]), p95_rest_ns=sorted(gaps)[-2],
                max_rest_ns=max(gaps), write_through_sync_ns=end-w['start_ns'],
                fsync_ns=end-start, mixed_busy_ticks=b[0]-a[0], mixed_softirq_ticks=b[1]-a[1])


def main():
    if len(sys.argv)!=2:
        raise SystemExit('usage: nfs04.py CANDIDATE/wiki/docs/testing/evidence/opt-02-phy/v6')
    closure = read('closure.json','7f96cfbaca9a4a73ae53cc2a7d9a4336deb0fbba47ada32b6eb5ef53a27f2864')['04']
    require(closure['readback']==closure['drained']==[list(t) for t in enumerate(ORDER,1)])
    require(closure['final']=='FINAL_OK' and closure['scope_retired'] and closure['restored_kib']==64)
    rows = read('samples.json','d91261294ca0c9f24edf520584e3a55ad1e23378d7dafd91d0272eb188c4cbe0')
    out = [reduce_arm(s,i,k) for i,(s,k) in enumerate(zip(rows,ORDER,strict=True),1)]
    # Each transfer has the same 32 MiB dose. Negative times mean faster.
    pair = []
    for a,b in ((1,0),(2,1),(4,5),(3,4)):
        x,y = out[a],out[b]
        first = x['first_ns']-y['first_ns']
        delta = x['complete_ns']-y['complete_ns']
        pair.append(dict(arms=[a+1,b+1], first_ns=first, rest_ns=delta-first,
                         total_ns=delta, rate_pct=100*(x['MiB_s']/y['MiB_s']-1)))
    print(json.dumps(dict(ram_only=out, contrasts=pair),indent=2,sort_keys=True))


if __name__=='__main__':
    main()
