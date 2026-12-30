"""ASYM-01. Paired contrasts from published physical ETH-06 rows, no new fit."""
from pathlib import Path
import hashlib
import json
import sys

HERE = Path(__file__).resolve().parent
M = 1 << 20
PINS = {
 '../hw-tx-01/v1/manifest.json': '6f27917f2758ec045c9825141e9fe8a7a3e4050c13bf78164fa6eccfdf3dd963',
 '../hw-tx-01/v1/clocks.json': 'fc8313753ef044387832ca51674e3d7fcd6375e289d004bec27cb81ce02272d5',
 'turn84-v1/plateau-84a.json': '8c4850469e741d21153e5bb8f485e41840cfc709a7f7664f181730ec1e6bf065',
 't0-85-v1/poll.json': '82a14fc7b0b87c3c12f8cd8aa975606808e943a7e9a399d812d0dad8a42c1393',
 'char-94-v1/flows.json': '811544992a033988d1f7066ab77ab45b4c0c83b4774f850601cdb7895d235e88',
 'char-94-v1/counts.json': '94450338b8267b1c7112d16e573db19cf632f7e046b5bf4d93df32083fe13c63',
 'close-95-v1/decision.json': '2fe9837781a9a8106bd80128c95b2b01ab12bc1e3f7bc31d92eb8ae14a4cda84',
 'close-95-v1/observed.json': '88e1bf7d284998251c243475dc6e1be1e0f48273bf157dd61f35baab59ee3ceb',
}


def need(ok, what):
    if not ok:
        raise ValueError(what)


def read(root, key):
    path, = [name for name in PINS if name.endswith('/'+key+'.json')]
    data = (root/path).read_bytes()
    need(hashlib.sha256(data).hexdigest() == PINS[path], path)
    return json.loads(data)


def cpu(ticks):
    need(len(ticks) == 8 and min(ticks) >= 0 and sum(ticks), 'ticks')
    return 10*(sum(ticks)-ticks[3]-ticks[4])


def delta(a, b):
    # The two ports share CPU time. One global bracket per trial.
    return {k:round(b[k]-a[k], 6) for k in (
        'rx_process_ms_MiB', 'global_ms', 'softirq_ms', 'rx_gap_ms', 'retrans')}


def solo84(rows):
    out = {}
    for d in rows:
        if '-rx-solo-' not in d['id']:
            continue
        tx, rx = d['tx']['tcp'], d['rx']['tcp']
        need(tx['bytes_acked'] == rx['bytes_received'] == d['size_B'] == 256*M,
             '84a delivered')
        # Receiver interval, with the same clock for both edges.
        t = d['time']
        out[d['port']] = dict(
            rx_process_ms_MiB=round(d['rx']['cpu_ns']/256e6, 6),
            global_ms_MiB=cpu(d['nas_ticks'])/256,
            softirq_ms_MiB=10*d['nas_ticks'][6]/256,
            rate_MiB_s=round(256e9/(t[2]-t[1]), 5),
            ns_per_segment_for_1_cpu_point=round(
                (t[2]-t[1])*.01/rx['data_segs_in'],3),
            tcp_segments=rx['data_segs_in'], retrans=tx['total_retrans'],
            dsack=tx['dsack_dups'], rto=tx['total_rto'])
    need(set(out) == {'ge0','ge1'}, '84a ports')
    return out


def mixed94(rows):
    out = {}
    for d in rows:
        pos = d['position']
        if not 33 <= pos <= 40:
            continue
        port = 1 if pos <= 36 else 0
        ge0, ge1 = d['flows']
        rx = d['flows'][port]
        need([ge0['port'],ge1['port']] == [0,1] and rx['role'] == 'rx' and
             d['MiB'] == 16 and d['rate'] == 2 and d['mode'] == [0,0] and
             d['overlap'] >= .99, '94 pair')
        for f in (ge0,ge1):
            need(f['nas_hz'] == 100 and f['rx_socket']['bytes_received'] ==
                 f['tx_socket']['bytes_acked'] == 16*M, '94 delivery')
        out[pos] = dict(selectors=d['selectors'], rx_port=port,
                        rx_process_ms_MiB=rx['nas_task_cpu_ns']/16e6,
                        global_ms=cpu(ge0['nas_ticks']),
                        softirq_ms=10*ge0['nas_ticks'][6],
                        rx_gap_ms=rx['rx_gap_ns']/1e6,
                        retrans=rx['tx_socket']['total_retrans'],
                        dsack=rx['tx_socket']['dsack_dups'], rto=rx['tx_socket']['total_rto'])
    contrasts = {}
    for i,j in [(33,35),(34,36),(37,38),(39,40)]:
        port = out[i]['rx_port']
        expected = out[i]['selectors'].split('/')
        need(expected[port] == '000', '94 control')
        expected[port] = '010'
        need('/'.join(expected) == out[j]['selectors'], '94 selector')
        contrasts[f'{i}-{j}'] = delta(out[i],out[j])
    return dict(observed=out, R1_minus_control=contrasts)


def solo95(rows, decision):
    need(decision['accepted'] == [1,2,3,4,7,8] and
         decision['excluded'] == [5,6,9,10,11,12], '95 exclusions')
    out = {}
    for i, mask in enumerate(('000','010','100','110'), 1):
        row = rows[i-1]
        s, d, x = row['spec'], row['detail'], row['extra']
        need(s['position'] == i and s['selectors'] == mask+'/'+mask and
             s['ge1_rx_MiB_at_2_MiB_s'] == 16 and
             all(row[k] for k in ('admitted','coverage','integrity',
                                  'postflight','probes_off','released')) and
             d['rx_sender']['bytes_acked'] == d['rx_receiver']['bytes_received']
             == 16*M, '95 admission')
        ticks = d['global_ticks']
        need(cpu(ticks) == row['metrics']['busy_ms'], '95 ticks')
        out[mask] = dict(rx_process_ms_MiB=x['rx_task_ms_MiB'],
                         global_ms=cpu(ticks), softirq_ms=ticks[6]*10,
                         rx_gap_ms=x['rx_recv_gap_ns']/1e6,
                         retrans=x['rx_total_retrans'], rto=x['rx_total_rto'],
                         dsack=x['rx_dsack_dups'], nic_deltas=d['nic_deltas'])
    return dict(observed=out, R1_minus_control={
        'rearm_off':delta(out['000'],out['010']),
        'rearm_on':delta(out['100'],out['110'])})


def budgets(poll, counts):
    hist = poll['target_packets_per_poll']
    need(sum(hist.values()) == poll['polls'] and
         poll['budget_histogram'] == {'64':poll['polls']}, '85 coverage')
    samples = {}
    for d in counts:
        if d['mode'] != 1 or d['direction'] != 'rx':
            continue
        c = d['counts']
        need(c['heads'] == 16*c['batches'] and not c['failed'], '94 bulk')
        samples[d['profile']] = {k:c[k] for k in
            ('gets','heads','pages','changed','batches','empty_bulk','failed')}
    return dict(polls85=poll['polls'], at_budget85=poll['at_budget'],
                max_target_packets85=max(map(int,hist)), rx_cache94=samples)


def sensitivity():
    # MTU 1500 with hardware prefix and FCS. Independent, aligned group model.
    # No inference on actual DMA accesses or transaction cost.
    groups = {n:{size:(size+n-1)//n for size in (66,1520,1536)}
              for n in (32,64,128)}
    # Empty of pending traffic, no service. Include preamble/SFD + IFG.
    fill_us = {size:round(128*(size+20)*8/1000,3) for size in (64,1518)}
    return dict(ideal_aligned_groups_by_width_B=groups,
                time_to_128_frames_at_1G_us=fill_us,
                ns_per_segment_for_1ms_MiB_at_1448=round(1e6*1448/M, 3))


def profile(root):
    clocks = read(root, 'clocks')
    need({c['port'] for c in clocks} == {'ge0','ge1'} and
         all(c['HZ'] == 100 and c['t_clk_Hz'] == 200000000 for c in clocks),
         'historical clock')
    pins = read(root, 'manifest')['sources']
    fields = ('a/napi96/a/driver.c', 'a/napi96/a/obj/.config',
              'a/napi96/a/obj/drivers/net/ethernet/marvell/mv643xx_eth.o',
              'a/napi96/dtb-a/H3-01B.dtb','b/inventory/f5-r1-passive/rings.txt')
    return dict(historical_tclk_Hz=clocks[0]['t_clk_Hz'],
                source_pins={k.split('/')[-1]:pins['eth-06/'+k]['sha256']
                             for k in fields},
                initial_sdma_le=hex(0x00800000 | 0x20 | 0x10 | 4),
                rx_coal_ticks_at_historical_tclk=
                (clocks[0]['t_clk_Hz']*250+31999999)//64000000)


def analyze(root):
    return dict(source_SHA256=PINS, profile=profile(root),
                solo84=solo84(read(root,'plateau-84a')['rows']),
                mixed94=mixed94(read(root,'flows')),
                solo95=solo95(read(root,'observed')['rows'],read(root,'decision')),
                budgets=budgets(read(root,'poll'),read(root,'counts')),
                sensitivity=sensitivity())


if __name__ == '__main__':
    base = Path(sys.argv[1]) if len(sys.argv)>1 else HERE.parents[3]/'wiki/docs/testing/evidence/eth06'
    print(json.dumps(analyze(base), sort_keys=True, indent=2))
