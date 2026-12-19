#!/usr/bin/env python3
"""Replay one isolated SMB deadline trial, relative to phase start."""
from pathlib import Path
import csv
import json
import sys
from reduce_timeline import check, reduce, rows


def replay(folder):
    rec = json.loads((folder/'phases.jsonl').read_text())
    smb = rec['smb']
    nfs = rec.get('nfs')
    check(rec['status']=='observed' and rec['name'] in ('H', 'W'), 'unexpected workload')
    check(smb['status']=='bench_cutoff' and smb['digest_match']
          and (nfs['verified'] if rec['name']=='H' else nfs is None),
          'invalid integrity/cutoff')
    nfs_progress = nfs['progress'] if nfs else []
    start = round(rec['start']*1e9)
    deadline = start+round(rec['seconds']*1e9)
    origin = deadline-round(smb['duration_s']*1e9)
    raw = rows(folder/'read.csv')
    data = reduce(folder/'read.csv', start, deadline)
    check(not data['errors'] and data['delivered']==smb['delivered_bytes']==smb['local_bytes'],'delivery mismatch')
    data.update(phase_start_to_observer_us=round((origin-start)/1000),
                warm_verified=rec['warm_verified'],md_read_sectors=rec['md_read_sectors'],
                resident_both_ends=all(p['resident']==p['pages'] for edge in ('cache_before','cache_after')
                                       for p in rec[edge].values()),
                observer_progress=[[round((origin-start)/1000+t*1e6),n] for t,n in smb['progress']])
    ns = lambda s: round(s*1e9)
    tcp, cookies = [], set()
    with (folder/'tcp-client.csv').open() as f:
        for record in csv.reader(f):
            if record[0]=='sample':
                at=int(record[1])*1000
                continue
            check(record[0]=='tcp','unknown TCP row')
            cookies.add(record[1])
            tcp.append((at,int(record[6])))
    check(len(cookies)==1,'require single connection')
    check(all(a<b and x<=y for (a,x),(b,y) in zip(tcp,tcp[1:])), 'TCP discontinuity')
    data['tcp_increases'] = [dict(prev_us=round((a-start)/1000),sample_us=round((b-start)/1000),
                                  bytes=y-x) for (a,x),(b,y) in zip(tcp,tcp[1:]) if y>x]
    spans = []
    for row in raw:
        if row['event']!='submit' or row['end_ns']>deadline: continue
        send = row['end_ns']
        # First completion of any READ after this submit, even for an earlier offset.
        rx = next((r for r in raw if send<r['end_ns']<=deadline and r['event']=='recv'),None)
        stop = rx['end_ns'] if rx else deadline
        samples = [(t,b) for t,b in tcp if send<t<=stop]
        count = sum(send<ns(t)<=stop for _,t,_ in nfs_progress)
        spans.append(dict(seq=row['seq'],first_recv=rx['seq'] if rx else None,
                          duration_us=round((stop-send)/1000),nfs_1MiB_returns=count,tcp_samples=len(samples),
                          tcp_first_us=round((samples[0][0]-start)/1000) if samples else None,
                          tcp_last_us=round((samples[-1][0]-start)/1000) if samples else None,
                          tcp_received_delta=samples[-1][1]-samples[0][1] if len(samples)>1 else None))
    data['submit_to_next_completion_or_deadline']=spans
    return data


if __name__=='__main__':
    print(json.dumps(replay(Path(sys.argv[1])),indent=2))
