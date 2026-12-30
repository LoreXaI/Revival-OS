"""DIAG-V3-RX. Non-overlapping byte ledger and break-even sensitivity."""
import hashlib
import json
from pathlib import Path
import sys


def ledger(size, adopted, header, rpc=262144):
    if (header not in (112,128) or size <= 0 or rpc != 262144
            or not 0 <= adopted <= size//4096):
        raise ValueError("outside N256 geometry")
    full, tail = divmod(size,4096)
    if tail not in (0,37):
        raise ValueError("only full pages plus optional 37-byte tail")
    # Aligned logical start, each complete page straddles an RPC source
    # page in REF. The 37-byte tail fits in one source and destination.
    return dict(ref_spans=2*full+bool(tail), align_spans=full+bool(tail),
                donated_pages=adopted, refill_slots=adopted,
                page_spans=full-adopted+bool(tail), residual_B=size-adopted*4096,
                offers=full, tcp_payload_B=size)


def replay(base):
    sources = {}
    def get(name):
        raw = (base/(name+'.json')).read_bytes()
        sources[name] = hashlib.sha256(raw).hexdigest()
        return json.loads(raw)
    tcp = get('asym-01-phy/v2/samples')['rows']
    hr = get('hr-softirq-01/nfs-v1/report')['02']
    if not hr['qualified'] or hr['write']['mountstats']['data']['operations'] != 257:
        raise ValueError('NFS fixture')
    event = get('opt-03/lcd-v1/runs')['runs']['event']['transfer']
    if not event['complete']:
        raise ValueError('partial')
    gaps = []
    for d in event['doses']:
        g = d['rx']['gaps_ns']
        gaps.append(dict(over_2ms=sum(x>2000000 for x in g),
                         excess_ns=sum(max(0,x-2000000) for x in g)))
    anchor = hr['write']['wall_MiB_s']
    costs = []
    for n in (0,128,252,256):
        for saving_ns in (-1000,0,500,2000):
            # net per donation after refill, fixed checks charged separately
            for check_ns in (0,100):
                delta = (n*saving_ns-256*check_ns)/1e6
                costs.append([n,saving_ns,check_ns,delta,delta*anchor/10])
    return dict(sources=sources, lcd_event=gaps,
                tcp_MiB_s=[[r['mode'],r['delivered_MiB_s']] for r in tcp
                           if r['timing_eligible'] and r['delivered_MiB_s']],
                hr_rewrite_MiB_s=anchor,hr_fsync_ns=hr['write']['fsync_ns'],
                geometry_16MiB37=[ledger(16777253,n,128) for n in (0,4032,4096)],
                columns=['adoptions_per_MiB','net_ns_per_adoption','check_ns_per_page',
                         'saved_ms_per_MiB','CPU_points_at_fixed_HR_rate'], sensitivity=costs)


if __name__ == '__main__':
    print(json.dumps(replay(Path(sys.argv[1])),indent=2,sort_keys=True))
