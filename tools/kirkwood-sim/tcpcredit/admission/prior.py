# SPDX-License-Identifier: GPL-3.0-or-later
"""TCP-CREDIT-03. Reconstruct only intervals witnessed on one clock."""
import sys

from dataset import decode
from diagv3.observations import render, source
from diagv3.timing import check, dist
from sim07b.episodes import _cluster
from tcpcredit.history import pick

BASE = 'bfe455c34e9f5bad338c1a76726f6c9308346f6c'


def rx85(load):
    rows = load('eth06/freeze-89-v1/clock')['ordered']
    poll = load('eth06/t0-85-v1/poll')
    elapsed = dist(r[1] for r in rows)
    check([elapsed[k] for k in ('n', 'p50_ns', 'p99_ns', 'max_ns')] ==
          [3376, 42340, 211035, 284270] and
          sum(r[2] > 0 for r in rows) == poll['polls_with_target_data'] == 1547 and
          max(r[3] for r in rows) == 38 and poll['at_budget'] == 0, 'F2.5 #7')
    clock = load('sim07/v2/rx-clock')['rows']
    lag = [ack-tail for _, tail, _, ack, *_ in clock]
    slow = [r for r, v in zip(clock, lag) if v >= 1000000]
    witness = load('eth06/f6-86-v1/block189')
    timeline = witness['timeline']
    orig, copy = [r for r in timeline if r['kind'] == 'rx']
    ack = next(r for r in timeline if r['kind'] == 'tx' and r['ack_relative_B'] == 0)
    check(len(clock) == 512 and lag.index(max(lag)) == 188 and max(lag) == ack['offset_ns']
          and orig['offset_ns'] == 0 and copy['length_B'] == orig['length_B'] == 376
          and orig['poll_relative'] < copy['poll_relative'] == ack['poll_relative']
          and copy['offset_ns'] < ack['offset_ns'], 'block 189')
    return dict(poll_elapsed=elapsed, max_work=38, budget=64, target_polls=1547,
                tail_to_covering_ACK=dist(lag), slow_at_least_1ms=len(slow),
                slow_post_poll_ppm=round(1e6*sum(r[3]-r[2] for r in slow)/sum(r[3]-r[1] for r in slow)),
                block189=dict(ack_advance_B=clock[188][4], copy_ns=copy['offset_ns'],
                    poll_ends_ns=[r['offset_ns'] for r in timeline if r['kind']=='poll_end'
                                  and 0 < r['offset_ns'] < copy['offset_ns']],
                    ack_driver_ns=ack['offset_ns'], copy_to_ack_ns=ack['offset_ns']-copy['offset_ns']))


def tx94(load, sim, episode):
    raw = load('eth06/physical-94-v1/igb')
    witness = load('ritrasmissioni/v1/witness')['igb']
    earlier = load('sim07/v2/witness')
    check(raw['capture_sha256'] == witness['capture'] == earlier['igb_capture_sha256'], '94')
    obs = raw['observer']
    c = _cluster(obs, earlier['prefixes'])
    check(c == episode['igb'], 'READ47 replay')
    start = obs['holes'][0]['t_ns']
    fills = [h['t_ns']-start+h['first_fill_ns'] for h in obs['holes']]
    segments = witness['tail']
    tail = max(segments, key=lambda r:r[0]+r[1])
    read = load('ritrasmissioni/v1/report')['read47']
    check(tail[1] == 360 and segments[read['before_fill']][3] == min(fills)
          and c['duration_ns'] == segments[-1][3] == tail[3]+read['remaining_ns']
          and all(r['newer_than_all'] > 0 for r in read['holes']), '94 ordered fills')
    return dict(jumps_ns=[r['t_ns']-start for r in obs['holes']], first_fills_ns=fills,
                terminal_ns=tail[3], terminal_to_first_fill_ns=min(fills)-tail[3],
                min_credit_margin_B=next(r['min_margin'] for r in sim['physical']['reads']
                                         if r['read']==47), **read, **c)


def ge1(load, history):
    ref = history['physical']['i3_direct_GE1_FULL_256_MiB']
    path, = [p for p in history['sources'] if p.endswith('/hr-softirq-01/ge1-v2/samples.json')]
    sample = load('hr-softirq-01/ge1-v2/samples', path.split(':')[0])
    rows = []
    for r in ref['rows']:
        order, i = r['id'].split('/')
        d = sample[order]['rows'][int(i)]
        tx, rx, host = d['sender']['delta'], d['receiver']['delta'], d['peer_tcp_ext']
        check(d['cap']==r['ring'] and d['drained'] and d['full_match']
              and not d['frame']['ge1']['rx_errors'] and tx['total_retrans']==r['retrans']==tx['dsack_dups']
              and host['TCPLossProbes']==r['peer_host_probes'], r['id'])
        rows.append(dict(pick(r, 'id mode ring retrans dsack rto peer_host_probes nas_host_to_zero'),
                         segment_delta=tx['data_segs_out']-rx['data_segs_in'],
                         ooo=rx['rcv_ooopack'], fast_host=host['TCPFastRetrans'],
                         recovery_host=host['TCPLossProbeRecovery']))
    sums = {k:sum(r[k] for r in rows) for k in rows[0] if k not in ('id','mode','ring')}
    check(len(rows)==12 and sums['retrans']==sums['dsack']==279 and sums['peer_host_probes']==311,
          'GE1 coverage')
    return dict(rows=rows, totals=sums, retrans_without_zero=sum(
        r['retrans'] for r in rows if not r['nas_host_to_zero']))


def report():
    pins = {}
    def load(stem, rev=BASE):
        return decode(source(stem+'.json', pins, rev))

    history = load('tcp-credit-01/v1/history')
    sim = load('sim07c/v1/report')
    episode = load('sim07/v2/episodes')
    b2 = episode['direct'][1]
    ctl = history['controls']
    check(b2['retx'] == ctl['physical_NAS_TX']['B2']['total_retrans'] == 526
          and sum(b2['phases'].values()) == b2['gap_ns'] and
          episode['b2']['b2_pair_sha256']==sim['b2']['sources'][b2['id']]['pair_sha256'], 'B2')
    physical = dict(RX85_NAS=rx85(load), TX94_READ47_Ryzen=tx94(load,sim,episode),
                    RX_GE1=ge1(load,history), RX_GE1_earlier=history['physical']['earlier_GE1_error_excluded'],
                    TX92_B2=dict(socket=ctl['physical_NAS_TX']['B2'], edges=episode['b2'], proxy=b2),
                    MEM03_SMB=ctl['physical_NAS_TX']['MEM03_SMB'])
    models = sim['b2']['models']
    examples = {k:dict(failed=v['failed'], min_flight_MSS=v['min_flight'],
                       grid=v['grid']['210']['scores'] if v['grid'] else None)
                for k,v in models.items()}
    guest = dict(G=[dict(scenario=r['case']['scenario'], **pick(r,
                     'drops retr repeated_B ooo probes dsack first_sack_ns first_copy_ns ack_in_ns ack_out_ns'))
                    for r in sim['guest']['G']['cases'] if r['case']['scenario'] in ('hold','late','drop')],
                 G5=pick(sim['credit5'],'clean retx at_right_edge at_write_edge dsack_after before_zero'),
                 MEM04_TX=history['pacing']['guest_ARM926_MEM04_TX_4MiB'])
    # The candidate revision is the one used by TCP-CREDIT-01, not the current checkout.
    tables = {}
    for ref, sha in list(pins.items()):
        rev, path = ref.split(':',1)
        folder, name = path.split('/evidence/')[1].rsplit('/',1)
        if (rev, folder) not in tables:
            sums = source(folder+'/SHA256SUMS.txt', pins, rev).decode().splitlines()
            tables[rev, folder] = [line.split() for line in sums]
        check([sha,name] in tables[rev, folder], 'digest '+ref)
        if rev != BASE:
            check(history['sources'][ref]==sha, 'history '+ref)
    return dict(schema='tcp-credit-03-prior-v1', fit_allowed=False, sources=pins,
                physical=physical, guest=guest, synthetic=dict(B2_grid_210ms=examples,
                MEM04_deficit=ctl['synthetic']['MEM04_deficit']))


if __name__ == '__main__':
    sys.stdout.buffer.write(render(report()))
