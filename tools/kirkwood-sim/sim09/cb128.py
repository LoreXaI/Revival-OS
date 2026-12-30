"""Conditional opportunity and break-even bounds, not packet classification."""
from asym01.dma.dma import ranges
from diagv3.timing import check


def geometry(n):
    check(20 <= n <= 128, 'short frame')
    prefix = (n+31) & ~31
    # Nominal fragment pool and H3 alignment from ASYM-01. No address trace.
    starts = [32768-i*1824+32 for i in range(1,18)]
    full = sum(ranges(a,1536) for a in starts)
    short = sum(ranges(a,prefix) for a in starts)
    return dict(byte_cnt=n, copied_B=n-6, prefix_B=prefix, device_B=1536,
                full_ranges=2*full, prefix_ranges=short+full, slots=len(starts))


def capacity(frames, octets, maximum=1536):
    # At most this many short frames, IF byte and packet counters share the
    # frame domain and both upper bounds hold. No inference from socket bytes.
    check(frames > 0 and maximum > 128 and 0 <= octets <= maximum*frames, 'frame envelope')
    return min(frames, (frames*maximum-octets)//(maximum-128))


def crossover(n, tested, overhead_ns, resolution_ns=20_000_000):
    check(0 <= n <= tested and overhead_ns >= 0 and resolution_ns > 0, 'opportunities')
    if not n:
        return None
    return round((tested*overhead_ns+resolution_ns)/n, 3)


def evaluate(data):
    ctl = data['rx_controls']['host_cb128']
    check(ctl['transitions']['maps'] == ctl['transitions']['unmaps'], 'DMA balance')
    templates = [geometry(n) for n in range(20,129)]
    check(all(t['copied_B']+2 <= t['prefix_B'] <= 128 and t['device_B']==1536 for t in templates),
          'synchronized span')
    g = data['receive']['ge0']['supervise-event/0']
    check(g['mib']==256 and g['profile']=='ref' and g['mode']=='copy','GE0')
    c = g['counts']
    p, b = c['ge0_rx_packets'], c['ge0_rx_bytes']
    upper = capacity(p,b)
    tx, = [a for a in data['receive']['ge0_flows'] if 'free-diag-single-tx' in a['name']]
    controls = tx['directions']['ge0']['return_no_payload']
    # Best-case return segment model ignores unrelated traffic, ineligible
    # frames, aggregation and retries. This is not a measured descriptor count.
    cases = {}
    for kind, tested, possible in [('large_RX',p,upper), ('TX_reverse_only',controls,controls)]:
        cases[kind] = dict(tested=tested, possible=possible, doses={})
        for mib in (256,512,1024):
            scale = mib//256
            cases[kind]['doses'][str(mib)] = [
                dict(admitted_pct=share, extra_per_test_ns=cost,
                     net_ns_per_copy_required=crossover(possible*scale*share//100,tested*scale,cost))
                for share in (0,25,50,100) for cost in (0,25,100)]
    return dict(frame_ceiling_B=1536, rx_octets=b, host=ctl,
                shapes=[geometry(n) for n in (20,64,72,96,128)], cases=cases)
