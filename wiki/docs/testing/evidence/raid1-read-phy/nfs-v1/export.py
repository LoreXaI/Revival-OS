"""One row per admitted arm, aligned to the principal reader."""
import csv, json, runpy, sys
from pathlib import Path
root = Path(__file__).resolve().parent
replay = runpy.run_path(str(root/'replay.py'))['replay']
writer = csv.writer(sys.stdout, delimiter='\t', lineterminator='\n')
writer.writerow(('profile arm md_KiB useful_MiB cold_pages READ_rpc FSINFO over_wire_KiB member_reads rd0_sectors rd1_sectors '
                 'extra_KiB IRQ7042 retrans first_ms last_ms MiB_s p50_ms p95_ms p99_ms max_ms '
                 'client_ms_MiB busy_ms_MiB iowait_ms_MiB softirq_ms_MiB second_ms listing_ms valid source_sha256').split())
for p in sys.argv[1:] or ['single','tandem']:
    raw = json.loads((root/(p+'.json')).read_bytes())
    doses, pairs = replay(raw)
    for i, (row, (v,_,x)) in enumerate(zip(raw['rows'], doses, strict=True)):
        a,b = row['frames'][0],row['frames'][2]
        sectors = [b['disk'][k][2]-a['disk'][k][2] for k in ('rd0','rd1')]
        timing = [v.get(k) for k in ('MiB_s','p50_ms','p95_ms','p99_ms','max_ms',
                  'process_ms_MiB','busy_ms_MiB','iowait_ms_MiB','softirq_ms_MiB','second_ms','listing_ms')]
        writer.writerow([p, ('AA1','AA2','REF1','MD512a','MD512b','REF2')[i],row['md_KiB'],
                         row['verified_B']//1048576,row['cold_pages'],x['READ'],row['nfs']['fsinfo_before']['operations'],
                         x['server_extra_B']/1024,x['reads'],*sectors,x['extra_KiB'],x['irq7042'],x['retrans'],
                         round(v['first_ms'],4), round(row['step_ns'][-1]/1e6,4),
                         *[round(t,5) if t is not None else '-' for t in timing], 'PASS',row['source']])
