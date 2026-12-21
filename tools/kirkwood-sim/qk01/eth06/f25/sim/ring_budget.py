"""ETH-06 F2.5. Offline accounting only. Python >= 3.10, stdlib."""
from pathlib import Path
import gzip
import json
from hashlib import sha256
from math import ceil
import argparse

PINS = {
    'ram05-v1/ram05.json': '22f6bc31d41639fb4ce9cca529f91e3edb1a5b24b61e1adc23019f84bb86532c',
    'repeats-v1/blocks.json': 'cfdde01607542340cacc4f2cb79e497035afc1b083230436b8dd4cf158400cac',
    'seg-v1/observations.json': '7cf8023f2323c389804cc6af8b7ef570244099950fc6859112ea3b3b2e532cd5',
    'qk-tcp-v1/frames1488.json.gz': 'a66f11732c80605e8fc5f0a4f39f59a08f3a8140dfc079aa786b35512bf5743a',
    'qk-tcp-v1/frames1500.json.gz': 'bb4660f4c438325a873db8fffac7bac462055c494a6b230152eb09e610f66550',
}
SIZES = (256, 1024, 4096, 16384, 32768, 65536)
STEPS = (1, 5, 17)
POLL, EVENT, TAIL = 184, 32, 64
# Illustrative sensitivities only. Columns are independent charges.
COST = {'zero': (0, 0, None), 'a': (100, 25, 512), 'b': (500, 100, 128)}


def read(root, rel):
    blob = (root / rel).read_bytes()
    if sha256(blob).hexdigest() != PINS[rel]:
        raise ValueError('digest: ' + rel)
    return json.loads(gzip.decompress(blob) if rel.endswith('.gz') else blob)


def series(seen, slots, stride=1, ring=True):
    """Poll ordinals start at one. Linear discard and circular overwrite differ."""
    if seen < 0 or slots <= 0 or stride <= 0:
        raise ValueError('geometry')
    eligible = (seen + stride - 1) // stride
    retained = min(eligible, slots)
    writes = eligible if ring else retained
    return dict(seen=seen, skipped=seen-eligible, discarded=eligible-writes,
                overwritten=writes-retained, retained=retained, writes=writes,
                first=1+(writes-retained)*stride if retained else None,
                last=1+(writes-1)*stride if retained else None)


def before(cap, preceding, following, trigger):
    """Rolling ring, one port. 'trigger' is one event on one port only."""
    if min(cap, preceding, following) < 0 or following > TAIL:
        raise ValueError('post')
    return min(preceding, max(0, cap-int(trigger)-following))


def pressure(count, size, clocks, elapsed_ns, ports=2):
    """One or two identical streams. Cost excludes filtering, counters and refill."""
    writes = ports*count
    volume = writes*size
    costs = {}
    for name, (clock_ns, cache_ns, mib_s) in COST.items():
        clock = writes*clocks*clock_ns
        # Pack records starting on a 32-byte boundary. Charge per record touch.
        period = (6, 7, 7, 6) if size == POLL else (1,)
        lines = (count//len(period))*sum(period)+sum(period[:count%len(period)])
        cache = ports*lines*cache_ns
        bandwidth = ceil(volume*10**9/(mib_s*2**20)) if mib_s else 0
        costs[name] = dict(clock_ns=clock, cache_ns=cache, bandwidth_ns=bandwidth,
                           serial_sum_ppm=(clock+cache+bandwidth)*10**6//elapsed_ns)
    return dict(logical_B=volume, overhead=costs,
                ns_per_write_for_1pct=elapsed_ns//(100*writes) if writes else None)


def scenario(ns, irq, polls, rx, tx, requests):
    events = irq + 2*polls + rx + tx + 2*requests
    return dict(ns=ns, irq=irq, polls=polls, rx=rx, tx=tx, requests=requests,
                events=events, events_s=round(events*10**9/ns, 2))


def survey(root):
    blocks = read(root, 'repeats-v1/blocks.json')
    rx = {}
    for b in blocks:
        for w in b['windows']:
            if w['direction'] != 'RX':
                continue
            fs = w['flows']
            key = f"b{b['block']}-{w['arm']}"
            ns, irq = w['all_ticks']*10**7, w['ge0_irq']
            d = sum(f['data_segs_out'] for f in fs)
            rx[key] = dict(ns=ns, irq=irq, segments=d,
                           retrans=sum(f['total_retrans'] for f in fs),
                           dsack=sum(f['dsack_dups'] for f in fs))
    def make(r, n):
        d = r['segments']
        return scenario(r['ns'], r['irq'], r['irq']*n, d, ceil(d*n/2), 0)
    # Choose the maximum explicitly under proxy model one.
    peak = max(rx, key=lambda k: make(rx[k], 1)['events_s'])
    cases = {'rx-half-'+peak: make(rx[peak], 1), 'rx-all-'+peak: make(rx[peak], 2)}
    tx, excluded = {}, []
    observations = read(root, 'seg-v1/observations.json')
    for group in ('free', 'matched4'):
        for r in observations[group]['rows']:
            if not r['eligible'] or r['status'] != 'complete':
                excluded.append(r['id'])
                continue
            mac = r['mac']
            base = scenario(sum(r['tx_ticks'])*10**9//r['tx_hz'], r['irq'], r['irq'],
                            mac['good_frames_received'], mac['tx_packets'], r['retrans'])
            tx[r['id']] = dict(proxy=base, sent_frames=mac['good_frames_sent'],
                               checks_peak_irq_s=max(round(n*100/cs, 2)
                                                     for cs, n in r['irq_intervals_cs_count']))
            if group == 'free':
                cases['seg-free'] = base
    ram = read(root, 'ram05-v1/ram05.json')
    ns, nas = ram['sink_from_begin_ns'][-1], ram['tcp']['nas']
    d = nas['data_segs_out']
    for label, rate, n, group, ack in [('compact', 1000, 1, 16, 2), ('dense', 3000, 2, 1, 1)]:
        irq = ceil(ns*rate/10**9)
        cases['ram05-'+label] = scenario(ns, irq, irq*n, nas['data_segs_in']+ceil(d/ack),
                                         ceil(d/group), nas['total_retrans'])
    return dict(f1_rx=rx, f1_tx=tx, excluded=excluded, ram05=nas), cases


def peak(times, us):
    """Maximum number of marks over sliding half-open windows [t,t+us)."""
    if us <= 0 or any(b < a for a, b in zip(times, times[1:])):
        raise ValueError('time')
    best = left = 0
    for i, t in enumerate(times):
        while times[left]+us <= t:
            left += 1
        best = max(best, i+1-left)
    return best


def bursts(root):
    out = {}
    for mtu in (1488, 1500):
        rows = read(root, 'qk-tcp-v1/frames%d.json.gz' % mtu)
        times = [r['t_us'] for r in rows if r['service'] == 'smb']
        out[mtu] = dict(smb_frames=len(times), span_us=times[-1]-times[0],
                        peak_frames_by_ms={ms:peak(times, ms*1000) for ms in (1, 10, 60, 200)},
                        shortest_us_by_marks={n:min((z-a for a, z in zip(times, times[n-1:])),
                                                     default=None) for n in (64, 959, 1024, 4096)})
    return out


def triggered(events, capacity, fraction, circular):
    """What if the anomalous record came at this rank? Entire 64-event tail local."""
    previous = (events-1)*fraction//100
    post = min(TAIL, events-previous-1)
    saved_before = (before(capacity, previous, post, True) if circular
                    else min(capacity, previous))
    return dict(preceding=previous, subsequent=post,
                pre_saved=saved_before, trigger_saved=circular or previous < capacity,
                post_saved=post if circular else min(post, max(0, capacity-previous-1)))


def budget(s, cap):
    events, polls, ns = s['events'], s['polls'], s['ns']
    result = dict(slots_per_port=cap, poll_bytes_two_ports=cap*2*POLL,
                  event_bytes_two_ports=cap*2*EVENT, full_pre=before(cap, cap, TAIL, True),
                  event_ring=series(events, cap), event_linear=series(events, cap, ring=False))
    result['uniform_pre_ms_at_rate'] = round(result['full_pre']*ns/(events*10**6), 3)
    result['uniform_pre_ms_capped_by_span'] = min(ns/10**6, result['uniform_pre_ms_at_rate'])
    result['event_linear_stop_ms_at_rate'] = round(min(events, cap)*ns/(events*10**6), 3)
    result['trigger_50pct'] = {mode:triggered(events, cap, 50, mode == 'ring')
                                for mode in ('linear', 'ring')}
    result['event_linear_cost_two_ports'] = pressure(min(cap, events), EVENT, 1, ns)
    result['poll'] = {}
    for stride in STEPS:
        modes = {}
        for mode in ('linear', 'ring'):
            row = series(polls, cap, stride, mode == 'ring')
            row['logical_B_one_port'] = row['writes']*POLL
            if mode == 'linear':
                row['linear_cost_two_ports'] = pressure(row['writes'], POLL, 9, ns)
            modes[mode] = row
        result['poll'][stride] = modes
    return result


def estimate(root):
    raw, cases = survey(root)
    for s in cases.values():
        s['by_capacity'] = [budget(s, cap) for cap in SIZES]
        s['event_cost_two_ports'] = pressure(s['events'], EVENT, 1, s['ns'])
        s['poll_cost_two_ports_ring'] = {
            step:pressure(series(s['polls'], 256, step)['writes'], POLL, 9, s['ns'])
            for step in STEPS}
    return dict(schema='eth06-ring-budget-v1', inputs=PINS, fit_allowed=False,
                authorizes_load=False, cost_clock_ns_cache_ns_per_line_MiB_s=COST,
                t0_sample_B=POLL, diagnostic_B=EVENT, post_global=TAIL,
                qk_frame_bursts=bursts(root), inputs_or_proxies=raw, hypotheses=cases)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('evidence', type=Path)
    print(json.dumps(estimate(parser.parse_args().evidence), sort_keys=True, indent=2))
