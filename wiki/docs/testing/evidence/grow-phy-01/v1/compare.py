"""Per-profile A/A and paired deltas. Only feed homogeneous, already matched rows."""
from math import isfinite

def resolution(row,key):
    n=row['MiB']
    if key=='busy_ms_MiB':
        return 10/n
    if key=='reader_cpu_ms_MiB':
        return 1e-6/n
    if key=='reads_MiB':
        return 1/n
    if key in ['reads','irq','READ','errors','retrans','timeouts','busy_ticks','iowait_ticks']:
        return 1
    if key=='raw_surplus_KiB':
        return .5
    if key.endswith('_ms'):
        return 1e-6
    if key.endswith('MiB_s'):
        first={'after1_MiB_s':1,'after16_MiB_s':16,'after32_MiB_s':32}.get(key,0)
        span=((int(n) if first else n)-first)*1e9/row[key]
        return row[key]/(span-1)
    raise ValueError(f'unknown resolution for {key}')

def compare(G,E=(),keys=('MiB_s','after1_MiB_s','after16_MiB_s','after32_MiB_s','first_ms',
                         'p95_ms','p99_ms','max_ms','busy_ms_MiB','reader_cpu_ms_MiB','reads_MiB',
                         'raw_surplus_KiB','irq','READ')):
    if E and len(G)!=len(E):raise ValueError('Pair rows by order before comparing')
    out={}
    for k in keys:
        if len(G)<2 or any(r.get(k) is None for r in [*G,*E]):continue
        ref=[r[k] for r in G]
        if not all(map(isfinite,ref)):continue
        step=max(resolution(r,k) for r in G)
        aa=max(max(ref)-min(ref),step)
        diff=[e[k]-g[k] for e,g in zip(E,G)]
        out[k]=dict(AA=aa,step=step,G512=ref,E256_minus_G512=diff,
                    beyond=[1 if d>aa else -1 if d< -aa else 0 for d in diff])
    return out
