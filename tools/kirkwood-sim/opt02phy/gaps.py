"""OPT-02-PHY observer audit from the public http.json. No guest or network."""
import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
if not (HERE / 'reducer.py').is_file():
    sys.path.insert(0, str(HERE.parent))
import reducer as r


def bounds(gaps, period, verify_ns):
    """Exact marginal limits conditional on the observed timeline, in ns.

    receive.c verifies after each 8 MiB and at the end. Verification is
    inside that gap. Only its sum is known. Holding all other time fixed,
    the marked gaps can retain a total of rem ns. No CPU attribution or
    prediction of a different schedule is implicit.
    """
    r.need(gaps and min(gaps) > 0 and period > 0, 'gap input')
    n = len(gaps)
    marked, other = [], []
    for i, t in enumerate(gaps, 1):
        (marked if i % period == 0 or i == n else other).append(t)
    marked.sort(reverse=True)
    other.sort(reverse=True)
    rem = sum(marked) - verify_ns
    r.need(0 <= rem <= sum(marked), 'verify outside marked gaps')
    raw = sorted(gaps, reverse=True)
    # Strictly more than all unmarked gaps. Ties give no identification.
    out = dict(marked=len(marked), above_all_unmarked=sum(
        v > max(other, default=0) for v in marked), marked_residual_ns=rem)
    for pct in (95, 99, 100):
        k = n - (pct*n + 99)//100 + 1  # k-th largest, nearest rank
        # Maximise the k-th value. j of the k elements use the shared
        # residual budget. They cannot exceed the j-th marked capacity.
        hi = 0
        for j in range(max(k-len(other), 0), min(k, len(marked))+1):
            t = other[k-j-1] if k > j else raw[0]
            if j:
                t = min(t, marked[j-1], rem//j)
            hi = max(hi, t)
        # Minimise the k-th value. At most k-1 elements may exceed t.
        # Leave that allowance to the largest marked capacities after
        # reserving the mandatory positions of unmarked values above t.
        lo, stop = 0, hi
        while lo < stop:
            t = (lo + stop)//2
            spare = k - 1 - sum(x > t for x in other)
            if spare >= 0 and rem <= (sum(marked[:spare]) +
                                      sum(min(t, x) for x in marked[spare:])):
                stop = t
            else:
                lo = t + 1
        r.need(0 <= lo <= hi <= raw[k-1], 'order bounds')
        out['p%d_ns' % pct] = [raw[k-1], lo, hi]
    return out


def abort(client, diag):
    """Net byte differences at four boundaries, not independent losses."""
    u = client['bytes']
    s = diag['socket_B']
    b = diag['read_B']
    d = 512*client['member_sectors']
    r.need(client['name'] == 'abort' and u == 65536, 'abort geometry')
    r.need(d >= b >= s >= u, 'incomparable abort counters')
    return dict(member_minus_verified_B=d-u, socket_minus_verified_B=s-u,
                read_minus_socket_B=b-s, member_minus_read_B=d-b)


def analyze(raw, results):
    """Use records validated by reducer.decode. Count TCP deltas once per mode."""
    r.need(set(raw) == set(results), 'runs')
    output = {}
    for run, profiles in results.items():
        rows = r.sections(raw[run]['rows'], 'PROFILE', 'END-PROFILE')
        streams, aborts, tcp = [], [], {}
        for profile, result in zip(rows, profiles, strict=True):
            tag = dict(server=result['app'], ra_KiB=result['ra_KiB'])
            modes = r.sections(profile, 'MODE', 'END-MODE')
            for mode, record in zip(modes, result['cases'], strict=True):
                key = record['mode']
                cnt = record['tcp']['RetransSegs']
                r.need(cnt >= 0 and key == mode[0][1], 'TCP interval')
                tcp[key] = tcp.get(key, 0) + cnt
                client = record['clients'][0]
                if key == 'stream':
                    vals, = r.fields(mode, 'GAPS')
                    gaps = list(map(int, vals))
                    v = client['verify_ns']
                    step = r.EXPECTED[key][2]
                    r.need(sum(gaps) == client['elapsed_ns'] and
                           len(gaps)*step == client['bytes'] and
                           8*r.M % step == 0, 'stream timeline')
                    stats = bounds(gaps, 8*r.M//step, v)
                    r.need(stats['p95_ns'][0]/1e6 == client['gap_ms'][1],
                           'p95 disagreement')
                    streams.append(dict(**tag, **stats, elapsed_ns=sum(gaps),
                                        verify_ns=v, RetransSegs=cnt))
                elif key == 'abort' and 'diag' in record:
                    delta = abort(client, record['diag'])
                    if result['app'] == 'media':
                        end, = result['events'][7]['DONE']
                        r.need(end['sent'] == record['diag']['socket_B'] and
                               not end['fallback'], 'media frontier')
                    aborts.append(dict(**tag, **delta))
        summary = None
        if aborts:
            summary = {k:sum(a[k] for a in aborts)
                       for k in aborts[0] if k.endswith('_B')}
            r.need(len(aborts) == len(streams) and
                   summary['member_minus_verified_B']*2 == sum(summary.values()),
                   'abort accounting')
        output[run] = dict(streams=streams, aborts=aborts, abort_totals=summary,
                           RetransSegs=tcp)
    return output


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('http_json', type=Path)
    args = parser.parse_args()
    raw = json.loads(args.http_json.read_bytes())
    r.need(set(raw) == set(r.RUNS), 'complete schedule')
    results = {n:r.decode(n, data) for n, data in raw.items()}
    print(r.render(analyze(raw, results)), end='')
