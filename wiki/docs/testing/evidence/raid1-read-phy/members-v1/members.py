"""Member-level transfer counters. No claim about concurrent dispatch."""
def check(ok, text):
    if not ok:
        raise ValueError(text)

def delta(pre, end):
    check(len(pre) in (11,15,17) and len(end)==len(pre), 'width')
    check(all(type(x) is int and x>=0 for x in pre+end), 'counter type')
    d=[b-a for a,b in zip(pre,end)]
    check(all(i==8 or v>=0 for i,v in enumerate(d)), 'counter reset')
    check(not any(d[4:8]+d[11:]), 'other operations')
    return dict(reads=d[0], merged=d[1], sectors=d[2], read_ms=d[3],
                in_flight=end[8], io_ms=d[9], weighted_ms=d[10])

def members(pre, end, drained):
    """Three storage snapshots, in order. Partitions, never added to parent disks."""
    keys=('rd0','rd1')
    rows={}
    for k in keys:
        a,b,c=pre[k],end[k],drained[k]
        check(a[8]==c[8]==0, 'not quiescent')
        early=delta(a,b)
        delta(b,c)
        row=delta(a,c)
        check(bool(row['reads'])==bool(row['sectors']), 'incomplete read accounting')
        rows[k]=dict(row,at_end=early,late_sectors=row['sectors']-early['sectors'],
                     mean_KiB=row['sectors']/2/row['reads'] if row['reads'] else None)
    sectors=sum(x['sectors'] for x in rows.values())
    check(sectors>0, 'no read')
    for row in rows.values():
        row['share_pct']=100*row['sectors']/sectors
    both=all(row['sectors'] for row in rows.values())
    return dict(members=rows,both_read=both,
                overlap='indeterminate' if both else 'no_second_read_observed')
