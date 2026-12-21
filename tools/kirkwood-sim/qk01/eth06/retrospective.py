# SPDX-License-Identifier: GPL-3.0-or-later
"""Test arithmetic compatibility of TX totals. No per-event attribution."""
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
from statistics import correlation

from .analysis import MEM03, MIB, P0_SHA, checked, require, ratios
from .geometry import hypothesis, predict, evidence

HERE = MEM03.parents[1] / 'eth06/retrospective-v1'
MSS = 1448
FRAMING = 4 + 52 + 64 + 16
P0_WINDOWS = '66432ecd8a75d8c1d24b9c1165bd35dfc3994fd06a4f793c431b16023c719b1e'


def solutions(n, size, full, last):
    """Integer feasibility of exactly two segment sizes, conditional on MSS.

    A compatible count is unique only under this restrictive assumption.
    A non-integer count falsifies that model, not the presence of any tail.
    """
    require(checked(full) and checked(last) and last <= full, 'geometry')
    n, size = checked(n), checked(size)
    if n == 0:
        require(size in (None, 0), 'zero count')
    if not n or size is None:
        return None
    deficit = full*n - size
    step = full - last
    if not step:
        return dict(compatible=deficit == 0, short_count=None)
    k, remainder = divmod(deficit, step)
    ok = 0 <= k <= n and not remainder
    return dict(compatible=ok, short_count=k if ok else None)


def project_p0(windows, tcp):
    """Produce anonymous P0 rows from the pinned pair of public blobs."""
    def rows(path, pin):
        data = Path(path).read_bytes()
        require(hashlib.sha256(data).hexdigest() == pin, 'P0 digest')
        return [json.loads(line) for line in data.splitlines()]

    def key(r):
        return r['session_id'], r['run_id'], r['window_id']

    apps = rows(windows, P0_WINDOWS)
    flows = rows(tcp, P0_SHA)
    idx = {(key(t), t['protocol']): t for t in flows}
    require(len(idx) == len(flows) == 16 and len(apps) == 8, 'P0 coverage')
    out = []
    for app in apps:
        require(app['integrity'] and app['status'] == 'success', 'P0 status')
        row = {k: app[k] for k in ('run_id', 'stage', 'negotiated_read_bytes',
               'read_actual_bytes', 'smb_max_pause_ns', 'smb_bytes', 'nfs_bytes', 'useful_ns')}
        for proto in ('smb', 'nfs'):
            t = idx.pop((key(app), proto))
            require(t['continuous'] and t['last_ns'] > t['first_ns'], 'P0 bracket')
            for k, v in t['delta'].items():
                require(checked(v) == t['after'][k] - t['before'][k], 'P0 delta')
            row[proto] = dict(t['delta'], span_ns=t['last_ns']-t['first_ns'])
            if proto=='smb':
                row['edges'] = [{k:t[edge][k] for k in ('bytes_acked','bytes_received')}
                                for edge in ('before','after')]
        out.append(row)
    require(not idx, 'unpaired flow')
    return dict(fit_allowed=False, rows=out)


def variants(payload, delta):
    """Assume a new segment at the start of each independently framed unit."""
    out = {}
    for prefix in (0, 80, 132, FRAMING, FRAMING+129):
        g = hypothesis(payload+prefix, MSS)
        out[str(prefix)] = dict(g, **solutions(delta['total_retrans'],
                                delta['bytes_retrans'], MSS, g['last_B']))
    return out


def p0_report(rows):
    out = {}
    for r in rows:
        k = r['run_id']
        require(k not in out and r['read_actual_bytes'] is None, 'P0 identity')
        length = r['negotiated_read_bytes']
        smb = r['smb']
        out[k] = dict(
            smb=classify(smb, MSS), nfs=classify(r['nfs'], MSS),
            negotiated_B=length, alternatives=variants(length, smb),
            bracket=accounting(smb['bytes_acked'],smb['bytes_received'],length),
            # Exploratory offsets from the first r4 S sample, not a P0 calibration.
            edges=[accounting(e['bytes_acked']-1911,e['bytes_received']-2425,length)
                   for e in r['edges']],
            delivered_remainder_B=r['smb_bytes'] % length,
            request_remainder_B=smb['bytes_received'] % 169,
            # The TCP bracket can cover partial messages at both ends.
            ack_remainder_B=smb['bytes_acked'] % (length+FRAMING),
            ack_with_extra_remainder_B=smb['bytes_acked'] % (length+FRAMING+129))
    require(len(out) == 8, 'P0 runs')
    return out


def classify(delta, mss, write_B=None):
    """Match hypothetical constant segment sizes inside one socket bracket.

    MSS may be an assumption. TCP counters are aggregates. Do not assign
    events to a particular read, write, ACK, probe, process or time span.
    """
    n, b = [checked(delta.get(k)) for k in ('total_retrans','bytes_retrans')]
    require(checked(mss), 'positive MSS')
    if write_B is not None:
        require(checked(write_B), 'positive write')
    residue = (write_B % mss or mss) if write_B else None
    enough = bool(n) and b is not None
    dsack = checked(delta.get('dsack_dups'))
    if n == 0:
        require(b in (None, 0), 'no retrans but positive bytes')
    return dict(n=n, bytes=b, average_B=b/n if enough else None,
                full_mss_residual_B=b-n*mss if enough else None,
                assumed_tail_B=residue,
                tail_residual_B=b-n*residue if enough and residue else None,
                dsack_dups=dsack, equal_dsack_count=dsack==n if n and dsack is not None else None,
                ratios=ratios(delta))


def totals(items):
    """Keep distinct denominators and missing observations in the report."""
    require(items, 'empty group')
    positive = [r for r in items if r['n']]
    observed = [r for r in positive if r['bytes'] is not None]
    return dict(windows=len(items), no_event=sum(r['n']==0 for r in items),
                missing_count=sum(r['n'] is None for r in items), positive=len(positive),
                byte_coverage=len(observed), retrans_with_bytes=sum(r['n'] for r in observed),
                repeated_B=sum(r['bytes'] for r in observed),
                full_match=sum(r['full_mss_residual_B']==0 for r in observed),
                tail_coverage=sum(r['tail_residual_B'] is not None for r in observed),
                tail_match=sum(r['tail_residual_B']==0 for r in observed),
                dsack_coverage=sum(r['dsack_dups'] is not None for r in positive),
                dsack_count_match=sum(r['equal_dsack_count'] is True for r in positive))


def f1_report(rows):
    groups = defaultdict(list)
    cases = {}
    seen = set()
    for r in rows:
        key = r['source'], r['target'], r['phase']
        require(key not in seen and r['id'] not in cases, 'F1 duplicate')
        seen.add(key)
        require(r['mss_B'] == [MSS, MSS] and r['tcp_payload_ack_B'] == r['MiB']*MIB,
                'F1 coverage')
        n = r['tcp_retrans']
        delta = dict(total_retrans=n, bytes_retrans=r['tcp_retrans_B'],
                     bytes_acked=r['tcp_payload_ack_B'], dsack_dups=r['tcp_dsack_dups'],
                     data_segs_out=r['tcp_data_segments_out'])
        flow = classify(delta, MSS, 65536)
        group = ('rx' if r['target']=='ge0' else 'tx' if r['source']=='ge0' else 'pc')
        group += '_free' if r['phase']=='free' else '_paced'
        groups[group].append(flow)
        cases[r['id']] = dict(group=group, flow=flow, global_probes=r['global_sender_tcp_loss_probes'],
            original_segment_residual=delta['data_segs_out']-n-r['MiB']*16*46,
            full_or_tail=solutions(n, flow['bytes'], MSS, flow['assumed_tail_B']))
    endpoints = ('ryzen', 'i3', 'ge0')
    expected = {(a,b,p) for a in endpoints for b in endpoints if a != b
                for p in ('pilot','matched4','matched8','free')}
    require(seen == expected, 'native cells')
    return dict(cases=cases, groups={k:totals(v) for k,v in groups.items()})


def mem03_report(batches):
    out = {}
    for batch in batches:
        rows = batch['windows']
        by_event = {}
        for event in (True, False):
            sub = [r for r in rows if bool(r['total_retrans']) == event]
            if not sub:
                continue
            positions = Counter()
            for r in sub:
                t = [0, *r['sink_ns'], r['elapsed_ns']]
                gaps = [b-a for a,b in zip(t,t[1:])]
                require(len(gaps)==8 and min(gaps)>=0 and r['gap45_ns']==gaps[4]
                        and r['max_gap_ns']==max(gaps), 'application clock')
                positions['tie' if gaps.count(max(gaps))>1 else str(gaps.index(max(gaps)))] += 1
            by_event[str(int(event))] = dict(
                counts=totals([classify(r, MSS) for r in sub]), max_gap_index=dict(positions),
                intermediate_sampling=sum(r['samples']>2 for r in sub),
                worker_interrupted=sum(r['coverage_interrupted'] for r in sub),
                receiver_ooo_known=sum(r['peer_ooo'] is not None for r in sub),
                receiver_ooo_positive=sum(bool(r['peer_ooo']) for r in sub))
        out[batch['session']] = by_event
    return out


def r5_report(rows):
    groups = defaultdict(list)
    h3 = []
    for r in rows:
        if r['direction'] != 'TX':
            continue
        name = '/'.join([r['batch'], r['protocol'], r['stack']])
        flow = classify(r, MSS)
        groups[name].append(flow)
        if r['batch']=='rc191-r5-smb-h3-aa-smb-01':
            h3.append((r['pause_ns'], flow['ratios']['retrans_per_acked_MiB']))
    require(len(h3)==12, 'H3 series')
    return dict(groups={k:totals(v) for k,v in groups.items()},
                h3_max_pause_vs_rate_pearson=round(correlation(*zip(*h3)), 6),
                excluded_receiver_only=sum(r['direction']=='RX' for r in rows))


def r4_report(d):
    out = {}
    for key in ('S','D'):
        nas = d[key]['nas']
        require(nas['ack_B'] == d[key]['peer']['recv_B'], 'r4 peer')
        out[key] = dict(tcp=classify(dict(total_retrans=nas['segments'],
            bytes_retrans=nas['retx_B'], bytes_acked=nas['ack_B']), MSS),
            positive_intervals=nas['positive_intervals'],
            matching_intervals=nas['residual_B_hist'].get('0', 0))
    c2 = d['c2']
    out['c2'] = {proto:dict(positive=v['positive'], full_match=v['residual_B_hist'].get('0',0))
                 for proto,v in c2.items()}
    out['c2']['smb']['one_short_8MiB'] = c2['smb']['residual_B_hist'].get(
        str((8*MIB+FRAMING)%MSS-MSS), 0)
    return out



def corroboration(root):
    '''Project separate archival controls from an exported historical tree.'''
    root = Path(root)
    base = root / 'tools/smb-datapath/qualification-8m/sim06'
    pins = {}

    def read(path):
        data = path.read_bytes()
        pins[str(path.relative_to(root))] = hashlib.sha256(data).hexdigest()
        return data

    wire = json.loads(read(root/'docs/evidence/v1.91-rc1/smb-server-data/k6-8m/p0-provider.json'))
    diag = []
    for r in wire['rows']:
        w = r['wire']
        require(w['single_read_geometry_matches'] and w['transform_overhead_bytes']==52,
                'relay framing')
        hist = w['message_bytes_histogram']
        require(sum((int(k)-80)*v for k,v in hist.items())==16*MIB, 'relay payload')
        diag.append(dict(index=r['sequence'], max_B=w['read_cap_bytes'], plaintext_B=hist,
                         requests_113=w['client_message_bytes_histogram'].get('113'),
                         controls_73=w['server_control_bytes_histogram'].get('73')))
    other = []
    for name in ('b1-geometry-01', 'p2-copy-observed-01', 'p2-copy-limit-01'):
        def load(label):
            return list(map(json.loads, read(base/name/(label+'.jsonl')).splitlines()))
        def key(r):
            require(r['session_id']==name, 'historical batch')
            return r['run_id'], r['window_id']
        apps = load('windows')
        tcp = [t for t in load('tcp') if t['protocol']=='smb']
        index = {key(t):t for t in tcp}
        require(len(apps)==len(tcp)==len(index), 'SMB controls')
        for r in apps:
            t = index.pop(key(r))
            require(t['continuous'] and r['status']=='success' and r['integrity'], 'control status')
            for k,v in t['delta'].items():
                require(checked(v)==t['after'][k]-t['before'][k], 'control delta')
            other.append(dict(batch=name, run=r['run_id'], observed_B=r['read_actual_bytes'],
                              negotiated_B=r['negotiated_read_bytes'], delta=t['delta']))
    return dict(fit_allowed=False, sources=pins, relay=diag, controls=other)


def accounting(ack, received, length):
    '''Test a greedy partition. Counts are arithmetic, not decoded requests.'''
    units, extra = divmod(checked(ack), length+FRAMING)
    controls, remainder = divmod(extra, 129)
    requests, residual = divmod(checked(received), 169)
    return dict(units=units, controls=controls, ack_remainder_B=remainder,
                request_units=requests, request_remainder_B=residual)


def screen_geometry(rows):
    out = {}
    for r in rows:
        shape = r['shape']
        plan = predict(shape)
        require(shape not in out and r['send_calls']==plan['releases']*plan['writes_per_release'],
                'shape or send count')
        out[shape] = evidence(plan, r['tx'])
    require(len(out)==4, 'four geometries')
    return out


def controls(rows):
    out = defaultdict(list)
    for r in rows:
        result = classify(r['delta'], MSS)
        out[r['batch']].append(result)
    return {k:dict(totals(v), nonzero_deficits=[-r['full_mss_residual_B']
             for r in v if r['full_mss_residual_B']]) for k,v in out.items()}


def plausible_tails(reports):
    '''Enumerate all constant short lengths compatible with every P0 120 KiB total.'''
    flows = [r['smb'] for r in reports.values() if r['negotiated_B']==122880]
    require(len(flows)==6 and all(r['n'] for r in flows), 'six comparisons')
    return [last for last in range(1, MSS)
            if all(solutions(r['n'],r['bytes'],MSS,last)['compatible'] for r in flows)]



def population(root):
    '''Deduplicate SIM06 by session/run/window/flow, never add subsets to totals.'''
    folder = Path(root) / 'tools/smb-datapath'
    inventory, flows = {}, {}
    for tcp in sorted(folder.glob('*/sim06/*/tcp.jsonl')):
        def rows(path):
            data = path.read_bytes()
            inventory[str(path.relative_to(folder))] = hashlib.sha256(data).hexdigest()
            return list(map(json.loads, data.splitlines()))
        def key(r):
            return r['session_id'], r['run_id'], r['window_id']
        apps = rows(tcp.with_name('windows.jsonl'))
        windows = {key(r): r for r in apps}
        require(len(apps)==len(windows), 'duplicate app')
        for t in rows(tcp):
            app = windows[key(t)]
            k = (*key(t), t['flow_id'])
            require(k not in flows and app['status']=='success', 'historical identity')
            d = t['delta']
            if t['continuous']:
                for name, value in d.items():
                    require(checked(value)==t['after'][name]-t['before'][name], 'counter delta')
            else:
                require(d is None, 'incomplete counter')
            flows[k] = dict(id='/'.join(k), read_cap=app['negotiated_read_bytes'],
                            protocol=t['protocol'], continuous=t['continuous'],
                            segments=d['total_retrans'] if d else None,
                            repeated_B=d['bytes_retrans'] if d else None)
    require(len(inventory)==76 and len(flows)==221, 'SIM06 population')
    return dict(fit_allowed=False, sources=inventory, rows=list(flows.values()))


def census(rows):
    groups = defaultdict(Counter)
    for r in rows:
        key = r['protocol']+'-'+str(r['read_cap'])
        g = groups[key]
        if not r['continuous']:
            g['excluded'] += 1
            continue
        n = checked(r['segments'])
        deficit = MSS*n-checked(r['repeated_B'])
        g['windows'] += 1
        g['positive'] += n>0
        g['full'] += bool(n) and not deficit
        g['short_64'] += 0 < deficit <= 64*n and deficit%64==0
        g['other'] += bool(deficit) and not (0 < deficit <= 64*n and deficit%64==0)
    return dict(groups)


def reduce_all():
    def read(name):
        d = json.loads((HERE/(name+'.json')).read_bytes())
        require(d['fit_allowed'] is False, 'retrospective only')
        return d
    p0 = p0_report(read('p0')['rows'])
    return dict(schema='eth06-tail-v1', fit_allowed=False, causal=False, mss_reference_B=MSS,
                r4=r4_report(read('r4')), r5=r5_report(read('r5')['rows']),
                mem03=mem03_report(read('mem03')['batches']), p0=p0,
                alternative_constant_tails_B=plausible_tails(p0),
                controls=controls(read('controls')['controls']),
                population=census(read('population')['rows']),
                geometry=screen_geometry(read('geometry')['rows']),
                f1=f1_report(read('native')['rows']),
                prospective={str(p):hypothesis(p+FRAMING, MSS) for p in (120032,120048,120064,122864,122880,122944)})


if __name__ == '__main__':
    import sys
    args = sys.argv[1:]
    require(len(args) in (0, 1, 2), 'optional archive root or P0 windows.jsonl tcp.jsonl')
    report = (corroboration(args[0]) if len(args)==1 else
              project_p0(*args) if args else reduce_all())
    print(json.dumps(report, sort_keys=True, indent=2, allow_nan=False))
