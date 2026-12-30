"""DMA API intervals, not observed cache cycles, packet classes or DRAM bytes."""
from pathlib import Path
import hashlib
import json
import sys
from collections import Counter

HERE = Path(__file__).resolve().parent


def need(x):
    if not x:
        raise ValueError('H3 evidence mismatch')


def ranges(offset, size):
    need(offset % 32 == size % 32 == 0)
    n = 0
    while size:
        take = min(1024, 4096-offset%4096, size)
        n += 1
        size -= take
        offset += take
    return n


def geometry(pool, extra):
    # Same mapped length; extra headroom consumed before map.
    payload = (1500+36+7)&~7
    stride = payload+32+256+extra
    slots = pool//stride
    offsets = [(pool-(i+1)*stride+32+extra)%4096 for i in range(slots)]
    hist = Counter(ranges(start,payload) for start in offsets)
    return dict(pool=pool, extra=extra, stride=stride, slots=slots,
                pairs_per_pass=dict(hist),
                mean_pairs_rx=round(2*sum(k*v for k,v in hist.items())/slots,6))


def main():
    pins = json.loads((HERE/'pins.json').read_text())
    need(len(sys.argv) in (2,6))
    for label, root in zip(('eth06','linux','obj','h3','dtb'),sys.argv[1:]):
        for key,digest in pins[label].items():
            need(hashlib.sha256((Path(root)/key).read_bytes()).hexdigest()==digest)
    if len(sys.argv)==6:
        cfg = (Path(sys.argv[3])/'.config').read_text().splitlines()
        for key in ('CPU_FEROCEON','CPU_CACHE_VIVT','CACHE_FEROCEON_L2','OUTER_CACHE',
                    'ARCH_HAS_SYNC_DMA_FOR_DEVICE','ARCH_HAS_SYNC_DMA_FOR_CPU','DMA_NEED_SYNC'):
            need('CONFIG_'+key+'=y' in cfg)
        need('CONFIG_ARM_L1_CACHE_SHIFT=5' in cfg)
        need('# CONFIG_HIGHMEM is not set' in cfg)
        need('# CONFIG_CACHE_FEROCEON_L2_WRITETHROUGH is not set' in cfg)
        dtb=Path(sys.argv[5]).read_bytes()
        need(b'marvell,kirkwood-cache' in dtb and b'dma-coherent' not in dtb)
    root = Path(sys.argv[1])
    midr = json.loads((root/'cache-91-v1/checks.json').read_text())
    need('88FR131 [56251311]' in str(midr['historical_clock']['lines']))
    source = json.loads((root/'t0-85-v1/observed.json').read_text())
    rows = []
    for row in source['windows']:
        if row['index'] not in (2,6):
            continue
        need(row['status']=='complete' and row['phase']=='t0')
        volume = row['metrics']['duration_ns']*row['metrics']['throughput_mib_s']/1e9
        need(abs(volume-32)<0.001)
        t = row['bank']['totals']
        rx = t['rx_desc']
        tx = t['map_tso_ok'] + t['map_head_ok'] + t['map_frag_ok']
        need(rx == t['rx_map_ok'] == t['unmap_rx'] == t['refill_ok'])
        need(tx == t['unmap_page']+t['unmap_single'])
        need(tx+t['coherent_reclaim']==t['tx_desc'])
        rows.append(dict(case=row['case'],index=row['index'],MiB=32,
                         rx_maps=rx,tx_maps=tx,tx_coherent=t['coherent_reclaim'],
                         retrans=row['metrics']['total_retrans'],
                         per_MiB=dict(rx_maps=rx/32,tx_maps=tx/32,
                                      rx_interval_B_per_pass=rx*1536//32,
                                      rx_L1_pairs=rx/32,
                                      rx_L2_pairs_min=4*rx/32,rx_L2_pairs_max=6*rx/32,
                                      rx_ns_for_1_ms_MiB=round(32e6/rx,2))))
    need([r['case'] for r in rows]==['tx-single','rx-single'])
    need({ranges(off,1536) for off in range(0,4096,32)}=={2,3})
    need(geometry(32768,0)['pairs_per_pass']=={2:13,3:4})
    need(ranges(2752,1536)==3 and ranges(3072,1536)==2 and ranges(3104,1536)==2 and ranges(3616,1536)==3)
    print(json.dumps(dict(windows=rows,model=[geometry(pool,extra)
                    for pool in (32768,4096) for extra in (0,96,224)]),
                    sort_keys=True,indent=2))


if __name__ == '__main__':
    main()
