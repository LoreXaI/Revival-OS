# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline S1 layout study. Conditional H3 accounting, no hardware timing fit."""
import csv
from collections import Counter, defaultdict
from functools import lru_cache
import json
from pathlib import Path
from statistics import median
import sys

from .f5_84.freeze import pack
from .f6_service import ROOT
from .sustained import MIB, NS, measure, require
from .t0_85.evidence import read

FOLDER = ROOT/'s1-87-v1'
PINS = {
    'ops.csv':'529536a60649795da7e601cecc7c7924ef974c87eb4caf2f2ae405c4b14e2eed',
    'arm.csv':'eff204d9b0c8e888453c8c31863299f15f602abe068dcff74fec1aa2e87073f3',
    'elapsed.csv':'56fc96ff647d24093ab2b0c748b4680b75653cdb56e11546e27ab34314159a5a',
}
READS = (256, 1024, 2048, 8192)
BATCHES = (122880, 130560, 131040, 131072, 131216, 135168)
PLANS = [(m,b) for m in ('direct','split144','iov') for b in BATCHES]+[('iov_first128',131216)]
PAGE, SLOT, BUDGET = 4096, 1920, 180224
# SG boundaries can coincide with a slot only at offsets divisible by
# gcd(4096,1920)=128. For other offsets the extrema in page count are at 1,4095.
PHASES = tuple(range(0,PAGE,128))+(1,4095)
META = '6caf8920131535b5bb435e1849ee4d3febb28b272bc8171b88281a16caf34169'


def ceil(n, k):
    return (n+k-1)//k


def parts(n, width):
    q,r = divmod(n,width)
    return (width,)*q + ((r,) if r else ())


def lots(mode, batch, payload):
    """Only large full-block S1 READs. Other shapes stay outside this model."""
    require((mode,batch) in PLANS and payload % 16 == 0 and
            batch <= payload <= 8*MIB, 'shape')
    if mode == 'iov_first128':
        tail = parts(payload-131072,131072)
        return (131216,)+tail, (131168,)+tail
    cbc = ((144,)+parts(payload,batch) if mode=='split144'
           else parts(payload+144,batch))
    return cbc, parts(payload+96,batch)


def readable(n, offset, budget):
    """Capacity for one RX list chain (empty child, single recv buffer)."""
    room = max(PAGE, budget//PAGE*PAGE)
    done = 0
    while done < n:
        if room-done < PAGE:
            return False
        done += min(n-done, room-done, 16*PAGE-(offset+done)%PAGE)
    return True


@lru_cache(None)
def links(n, a):
    """TDMA data transfers for one unmerged page list."""
    require(0 <= a < PAGE and n > 0, 'SG offset')
    # Both SRAM and page boundaries split transfers, coincident cuts count once.
    coincident = sum(pos % SLOT == 0 for pos in range(PAGE-a,n,PAGE))
    return ceil(n,SLOT) + (n-1+a)//PAGE - coincident


@lru_cache(None)
def operation(n, a):
    require(n % 16 == 0 and 0 < n <= BUDGET and readable(n,a,BUDGET), 'one request')
    src, dst, slots = ceil(n,PAGE), ceil(n+a,PAGE), ceil(n,SLOT)
    desc = 2*slots+1+links(n,0)+links(n,a)
    return (src,dst,ceil(dst,16),slots,desc,desc*32+slots*128)


def estimate(counts):
    # Reuse of the same workspace across all calls in a READ. No sum of
    # per-lot extrema at incompatible offsets. Counts are cumulative except peaks.
    cases = []
    for a in PHASES:
        items = [(c,operation(n,a)) for n,c in counts.items()]
        fields = [sum(c*v[i] for c,v in items) for i in range(5)]
        cases.append(fields+[max(v[5] for _,v in items)])
    tx,rx,nodes,q,desc,peak = zip(*cases)
    require(min(tx)==max(tx) and min(q)==max(q),'input layout')
    bounds = lambda values:[min(values),max(values)]
    return dict(tx_pages=tx[0], rx_pages=bounds(rx), rx_nodes=bounds(nodes),
                slots=q[0], descriptors=bounds(desc), pool_payload_peak_B=bounds(peak),
                descriptors_at_0_16=[sum(c*operation(n,a)[4] for n,c in counts.items())
                                     for a in (0,16)])


def shape(mode,batch,kib):
    size = kib*1024
    c,e = lots(mode,batch,size)
    # First 64 B are a private prefix. Direct still gathers the two headers.
    copied = dict(direct=batch-64,split144=80).get(mode,0)
    ops = len(c)+len(e)
    expected = dict(message_B=size+80,cbc=len(c),ecb=len(e),cbc_B=sum(c),ecb_B=sum(e),
                    max_B=max(c+e),gather_B=copied,inplace_B=size+80,workspace_wipe_B=batch+32,
                    first_cbc_B=c[0],first_ecb_B=e[0],last_cbc_B=c[-1],last_ecb_B=e[-1],
                    setup=6,accept=2,send=ops,recv=ops,close=4,
                    first_iov=4 if mode.startswith('iov') else 1,borrowed_B=size+80-copied)
    require(sum(c)==size+144 and sum(e)==size+96,'cipher lengths')
    return expected


def rows(folder, name):
    lines = read(folder/name, PINS[name]).decode('ascii').splitlines()
    for r in csv.DictReader(lines):
        mode,b,k = r.pop('mode'),int(r.pop('batch_B')),int(r.pop('read_KiB'))
        yield (mode,b,k),r


def check_tables(folder):
    expected = {(m,b,k) for m,b in PLANS for k in READS}
    for name in ('ops.csv','arm.csv'):
        seen = set()
        for key,row in rows(folder,name):
            require(key in expected-seen and row.pop('entry')=='read', 'case')
            seen.add(key)
            model = shape(*key)
            if name=='arm.csv':
                for k in ('setup','accept','send','recv','close'):
                    model[k] = 0
            require({k:int(v) for k,v in row.items()} == model, 'fixture drift '+str(key))
        require(seen==expected,'coverage')


def costs(folder):
    samples = defaultdict(dict)
    for i,(key,row) in enumerate(rows(folder,'elapsed.csv')):
        x = {k:int(v) for k,v in row.items()}
        r,j,a,s = i//152,i//38%4,i//19%2,i%19
        m,b = PLANS[((18-s if r%2 else s)*7+5*(r//2))%19]
        k = READS[(j+r)%4]
        require(key==(m,b,k) and (r,s,(r+a)%2*56)==(x['round'],x['slot'],x['offset']),
                'timing design')
        model = shape(*key)
        require(all(x[field]==model[field] for field in ('cbc','ecb','gather_B'))
                and min(x['cpu_ns'],x['wall_ns'])>0, 'timed shape')
        samples[(*key,x['offset'])][r] = (x['cpu_ns'],x['wall_ns'])
    require(len(samples)==152 and all(set(x)==set(range(6)) for x in samples.values()),'timing')
    out = []
    for (m,b,k,a),current in sorted(samples.items()):
        ref = samples['direct',122880,k,a]
        fixed = samples['direct',b,k,a]
        pair = lambda base:[current[r][0]-base[r][0] for r in range(6)]
        cpu,wall = zip(*current.values())
        out.append(dict(mode=m,batch_B=b,read_KiB=k,offset=a,median_wall_ns=median(wall),
                        cpu_ns=[min(cpu),median(cpu),max(cpu)],
                        median_delta_control_ns=median(pair(ref)),median_delta_fixed_ns=median(pair(fixed)),
                        lower_than_control=sum(v<0 for v in pair(ref)),
                        lower_than_fixed=sum(v<0 for v in pair(fixed))))
    return out


def describe(m,b,k,mib):
    require(k in READS and mib in (49,4097), "delivery grid")
    cap = k*1024
    full,tail = divmod(mib*MIB,cap)
    c,e = Counter(),Counter()
    for n,count in ((cap,full),(tail,1)):
        if n and count:
            a,z = lots(m,b,n)
            for vector, hist in ((a,c),(z,e)):
                for value,f in Counter(vector).items():
                    hist[value] += f*count
    nread = full+bool(tail)
    reqs = c.total()+e.total()
    sent = sum(n*count for n,count in (c+e).items())
    require(sent==2*mib*MIB+240*nread, 'input copies')
    meta = shape(m,b,k)
    tally = estimate(c+e)
    # First page of vector CBC contains four pieces. Remaining sends are flat.
    split_pages = nread if m.startswith('iov') else 0
    full_pages = sum((n//PAGE)*v for n,v in (c+e).items()) - split_pages
    return dict(mode=m, batch_B=b, read_KiB=k, size_MiB=mib, reads=nread,
                cbc=c.total(),ecb=e.total(),gather_B=nread*meta['gather_B'],
                payload_gather_B=nread*max(0,meta['gather_B']-80),
                workspace_B=b+32, wipe_B=nread*(b+32), xor_B=mib*MIB+80*nread,
                calls=12*nread+2*reqs, af_alg_input_B=sent,
                memcpy_from_msg_calls=tally['tx_pages'],
                user_copy_spans=tally['tx_pages']+3*split_pages,
                full_page_single_span=full_pages, other_span_B=sent-full_pages*PAGE,
                map_sg=2*reqs, unmap_sg=2*reqs, tdma_payload_B=2*sent,
                tdma_control_B=256*reqs+32*(tally['slots']-reqs),
                completions_if_one_per_request=reqs, **tally)


def full_lot(n):
    return dict(bytes=n,peak_tx_pages=ceil(n,PAGE),headroom_B=BUDGET-n,
                page_budget_B=PAGE*ceil(n,PAGE), **estimate({n:1}))


def phases():
    samples = json.loads(read(ROOT.parent/'qk01/mem-v1/geometry.json',META))
    require(len(samples)==7 and all(r['payload_mod64']==56 and r['src_mod64']==40
            and r['src_mod64']==(r['payload_mod64']-144)%64 for r in samples),'geometry')
    views = []
    for m,b in PLANS:
        c,_ = lots(m,b,8*MIB)
        pos = -144
        starts = Counter()
        for n in c:
            if pos>=0:
                starts[(pos+56)%64] += 1
            pos += n
        require(pos==8*MIB,'end')
        views.append(dict(mode=m,batch_B=b,subsequent_starts_mod64={str(k):v for k,v in starts.items()}))
    return views


def scan(k):
    # Fixed multi-iovec width only. No hardware extrapolation.
    size = k*1024
    options = []
    for b in range(122880,135169,16):
        c = parts(size+144,b)
        e = parts(size+96,b)
        options.append((len(c)+len(e),sum(ceil(n,PAGE) for n in c+e),b))
    best = min(options)
    target = 2*(k//128)
    return dict(read_KiB=k,widths=len(options),min_ops=best[0],
                min_pages_at_min_ops=best[1],first_width_at_both_B=best[2],
                first_width_at_target_B=min(b for ops,pages,b in options if ops<=target),
                target_ops=target)


def model(folder):
    check_tables(folder)
    return dict(schema='eth06-s1-layout-v1',fit_allowed=False, promotion=False,
                origin='S1 offline fixtures and conditional H3 accounting, no physical measurements',
                limits=['4 KiB pages, one complete child request per send, unmerged SG, 1920 B SRAM step.',
                        'Ranges over output buffer phase. Pages, nodes and mappings are cumulative.',
                        'No pin latency, bus amplification, cache time, IRQ count or per-service CPU inferred.'],
                pins=PINS, mem02_sha256=META, normalized_child_budget_B=BUDGET,
                lots=[full_lot(n) for n in (*BATCHES,131168,144)], phases=phases(),
                sweep=[scan(k) for k in READS],
                cases=[describe(m,b,k,size) for size in (49,4097) for k in READS for m,b in PLANS])


def continuity(m,b,k,mib,rate,mode):
    """Serial complete READ delivery. A synthetic perturbation tests attribution."""
    require(k in READS and mib in (49,4097) and rate in (4,8,12,16), 'scenario')
    cap, size = k*1024, mib*MIB
    require(mode in ('neutral','sensitivity','shared','interruption'),'mode')
    gaps = {}
    for n in {cap, size%cap}-{0}:
        c,e = lots(m,b,n)
        # Uniform illustrative prices for marginal costs, not estimates.
        d = sum(operation(amount,16)[4] for amount in c+e)
        cpu = shape(m,b,n//1024)['gather_B']*2+(len(c)+len(e))*25000+50*d
        gaps[n] = (ceil(n*NS,rate*MIB),cpu if mode != 'neutral' else 0)
    when = work = 0
    rows = []
    phase = None
    for start in range(0,size,cap):
        n = min(size-start,cap)
        base,cpu = gaps[n]
        work += cpu
        stall = 0
        if mode in ('shared','interruption') and start <= 2**31 < start+n:
            stall = NS//10 if mode=='shared' else 5*NS
            phase = (when,when+stall)
        stop = when+base+stall+(ceil(cpu*4,3) if mode=='shared' else cpu)
        rows.append((when,stop,start+n))
        when = stop
    report = measure(rows,size,phase=phase,reference_Bps=(rate*MIB if phase else None))
    elapsed = sorted(b-a for a,b,_ in rows)
    return dict(scenario=mode,mode=m,batch_B=b,read_KiB=k,size_MiB=mib,residual_MiB_s=rate,
                marginal_cpu_ns=work,duration_ns=when,max_gap_ns=report['longest_gap_ns'],
                p99_ns=elapsed[(99*len(rows)-1)//100],over_500ms=report['count_ge_500ms'],
                min_MiB_s=[r['MiB_s'] if r else None for r in report['minima'].values()],
                first_pause=report['first_gap_ge_500ms'],recovery=report['recovery'],
                crossing_gap_ns=[r['gap_ns'] for r in report['crossings']])


def series():
    cells, full = [], []
    for k in READS:
        for mode in ('neutral','sensitivity','shared','interruption'):
            for rate in (4,8,12,16):
                for size in (49,4097):
                    if size==49 and mode in ('shared','interruption'):
                        continue
                    a = [continuity(m,b,k,size,rate,mode) for m,b in PLANS]
                    gaps = [r['max_gap_ns'] for r in a]
                    cells.append(dict(scenario=mode,read_KiB=k,size_MiB=size,rate=rate,
                                      range_ns=[min(gaps),max(gaps)],
                                      count_with_500ms=sum(v>=NS//2 for v in gaps)))
                    if rate==12 and size==4097 and mode=='shared':
                        full.extend(a)
    return dict(schema='eth06-s1-delivery-v1',fit_allowed=False,source_kind='scenario',
                assumptions=['One READ outstanding, atomic publication at completion.',
                             'Base 4/8/12/16 MiB/s excludes variable work. Neutral has no prices.',
                             'Other modes: 2 ns/gathered B + 25 us/request + 50 ns/descriptor at output phase 16.',
                             'Shared: 75% CPU for variable work, one 100 ms hold across 2 GiB.',
                             'Interruption: instead inject 5 s at 2 GiB, no CPU competition.',
                             'Minima 1 and 5 s. Crossings 2000000000, 2^31 and 2^32 B when present.',
                             'Recovery needs two 1 s windows at >=90% of residual rate. Missing is censored.'],
                scenario_count=len(cells)*len(PLANS),grid=cells,shared_12=full)


def paired(folder):
    samples = defaultdict(dict)
    for (m,b,k),r in rows(folder,'elapsed.csv'):
        samples[m,b][k,int(r['offset']),int(r['round'])] = int(r['cpu_ns'])
    tests = [(('iov',122880),('direct',122880)),(('iov',135168),('iov',122880)),
             (('iov_first128',131216),('iov',135168)),(('split144',131072),('iov',131072))]
    out = []
    for a,z in tests:
        values = {key:t-samples[z][key] for key,t in samples[a].items()}
        out.append(dict(first=a,second=z,lower=sum(v<0 for v in values.values()),n=len(values),
                        by_read=[dict(kib=k,offset=o,median_delta_ns=median(
                            values[k,o,r] for r in range(6))) for k in READS for o in (0,56)]))
    return out


def replay(folder,save=False):
    from .s1lab.check import check
    from mem02.review import review
    check(folder)
    simulation = model(folder)
    simulation['mem02_full_slot_control'] = review(ROOT.parent/'qk01/mem-v1')['mix']
    from mem02.cost import CopyTable
    table = CopyTable(json.loads((ROOT.parent/'qk01/mem-v1/lines.json').read_bytes()))
    simulation['mem02_page_controls'] = dict(
        scope='H3 userspace 4096 B, destination offset zero. Kernel copy_from_user CPU unknown.',
        cpu_ns_per_access={op:{str(src):table.cost(op,PAGE,src,0)
                              for src in (0,1,4,8,16,24,28,31,32,33)}
                           for op in ('copy','reuse')})
    h3 = json.loads(read(folder/'h3.json','1d099a4e8ef519509554b6da861b51927d2d5fad978585a808185526f9fc0d58'))
    require(set(h3['source']['defaults'].values()) == {BUDGET}, 'H3 budgets')
    for rec in h3['batches']:
        x = full_lot(rec['n_B'])
        require(x['descriptors']==rec['desc_span'] and x['pool_payload_peak_B']==rec['pool_B']
                and x['descriptors_at_0_16']==[rec['desc_a0'],rec['desc_a16']]
                and x['slots']==rec['q'] and x['rx_pages']==rec['rx_pages'], 'kernel cross-check')
    clocks = dict(schema='eth06-s1-clock-v1',fit_allowed=False,source_kind='host',
                  scope='tx_read, AF_ALG AES-NI. CPU range min,median,max. Six paired rounds. No network.',
                  cells=costs(folder),paired=paired(folder))
    for name,obj in [('layouts',simulation),('cpu',clocks),('continuity',series())]:
        path = folder/(name+'.json')
        payload = pack(obj)
        if save:
            with path.open('xb') as f:
                f.write(payload)
        else:
            require(path.read_bytes()==payload,'replay '+name)
        print(name,len(payload))


if __name__ == '__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--create':
        replay(Path(sys.argv[2]),True)
    elif len(sys.argv)==1:
        replay(FOLDER)
    else:
        raise SystemExit('python3 -B -m eth06.f6_layout [--create PRIVATE_EXTRACT_DIR]')
