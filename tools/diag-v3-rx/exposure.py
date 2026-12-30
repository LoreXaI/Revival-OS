"""Read already acquired, anonymized snapshots. No network or service operations."""
import math


def summarize(duration_ns, dose, cpu_delta, hz, gaps_ns, before, after):
    """CPU ticks in /proc/stat order. Per-block durations exclude final fsync.
    before and after contain stabilized rxpage counters, no wrap permitted.
    """
    if (duration_ns <= 0 or dose <= 0 or hz <= 0 or not gaps_ns or min(gaps_ns) < 0
            or len(cpu_delta) < 8 or min(cpu_delta) < 0 or len(before)!=5 or len(after)!=5):
        raise ValueError('incomplete window')
    gaps = sorted(gaps_ns)
    mib = dose / 1048576
    eligible, adopted, hit, error, noslot = delta = [y-x for x,y in zip(before, after)]
    if min(delta) < 0 or adopted+hit > eligible or adopted*4096 > dose or error:
        raise ValueError('counter reset, error or competing flow')
    return dict(wall_MiB_s=mib*1e9/duration_ns,
                busy_ms_MiB=1000*sum(cpu_delta[i] for i in (0,1,2,5,6,7))/hz/mib,
                softirq_ms_MiB=1000*cpu_delta[6]/hz/mib,
                quantiles_ns={p:gaps[math.ceil(len(gaps)*p/100)-1] for p in (50,95,99,100)},
                excess_ns=sum(max(0,n-2000000) for n in gaps), counters=delta,
                skipped_payload_B=adopted*4096)


if __name__ == '__main__':
    args = (1000000000,1048576,[0,0,9,90,0,0,1,0],100,[1,3000000],[0]*5)
    row = summarize(*args,[256,256,0,0,0])
    assert (row['busy_ms_MiB'],row['excess_ns'],row['skipped_payload_B']) == (100,1000000,1048576)
    for invalid in ([0,1,0,0,0],[257,257,0,0,0],[0,0,0,1,0],[-1,0,0,0,0]):
        try:
            summarize(*args,invalid)
        except ValueError:
            continue
        raise AssertionError(invalid)
