"""Observational constraints for TCP-CREDIT-01, independent of policy selection."""
from dataset import decode
from diagv3.observations import source
from diagv3.timing import check


SIM = '90e2d4f45ff7965cbc0024511ab1960997f8c5f9'
CAND = '9427f078342b52bb1b60de902ff06e583de2ed0a'


def pick(row, fields):
    return {k: row[k] for k in fields.split()}


def totals(rows):
    # Duration weighted. Never convert time flagged by the sender into CPU or savings.
    sums = {field: sum(row[field] for row in rows) for field in
            ('busy_us', 'rwnd_us', 'sndbuf_us', 'retrans', 'dsack', 'rto', 'peer_host_probes')}
    return dict(sums, n=len(rows), rwnd_pct_busy=round(100*sums['rwnd_us']/sums['busy_us'], 6))


def sender(d, g, suffix='_us'):
    # NAS and peer have independent accounting clocks.
    return dict(busy_us=d['busy_time'+suffix], rwnd_us=d['rwnd_limited'+suffix],
                sndbuf_us=d['sndbuf_limited'+suffix], retrans=d['total_retrans'],
                dsack=d['dsack_dups'], rto=d['total_rto'], repeated_B=d['bytes_retrans'],
                snd_wnd_edges_B=g['snd_wnd'], snd_mss_B=g['snd_mss'])


def frame(f):
    return dict(nas_host_to_zero=f['TcpExt']['TCPToZeroWindowAdv'],
                nas_host_from_zero=f['TcpExt']['TCPFromZeroWindowAdv'])


def physical(load, h3):
    ge1 = load('hr-softirq-01/ge1-v2/samples.json', CAND)
    rows = []
    for order in 'ab':
        for sample in ge1[order]['rows']:
            key = f"{order}/{sample['index']}"
            raw = sample['sender']
            ref = h3['ge1'][key]
            row = sender(raw['delta'], raw['gauges'])
            check(sample['full_match'] and sample['drained'] and sample['readback']
                  and not sample['frame']['ge1']['rx_errors'] and not ref['excluded'], key)
            check(sample['cap'] == ref['ring'] and sample['mode'] == ref['mode']
                  and all(row[k] == ref[k] for k in ('retrans','dsack','rto'))
                  and sample['peer_tcp_ext']['TCPLossProbes'] == ref['host_loss_probes'], key)
            rows.append(dict(row, **frame(sample['frame']), id=key,
                             peer_host_probes=ref['host_loss_probes'],
                             **pick(ref, 'mode ring primary n delivered_MiB_s p99_ns')))
    check(len(rows) == 12 and len({r['id'] for r in rows}) == 12, 'GE1 coverage')
    groups = {str(r): totals([v for v in rows if v['ring'] == r]) for r in (128,160,256)}
    modes = {m: totals([v for v in rows if v['mode'] == m]) for m in ('free','burst')}

    # Keep the older error-bearing dose separate, even though its ring also read 128.
    bad = load('asym-01-phy/v5/first.json', CAND)['rows'][0]
    mac = load('asym-01-phy/v5/ethtool-S-eth1.txt', CAND).decode()
    events = {k.strip(): int(v) for line in mac.splitlines() if ':' in line
              for k,v in [line.split(':',1)] if v.strip().isdigit()}
    check(bad['edge']['ge1']['rx_errors'] == events['bad_frames_received'] == 30, 'MAC')
    error = dict(frame_rx_errors=30, cumulative_mac=pick(events,'bad_crc_event mac_receive_error rx_overrun'),
                 **sender(bad['sender']['delta'],bad['sender']['gauges']))

    # The unpaced pair has two sockets with different senders and only partial overlap.
    bi = next(r for r in load('hr-softirq-01/ge0-v1/samples.json', CAND)
              if r['name'].endswith('free-diag-bi-02'))
    flow = next(r for r in h3['ge0_flows'] if r['name'] == bi['name'])
    dual = dict(overlap_nas=flow['ge0'])
    for endpoint, label in [('ge0','NAS_to_Ryzen'), ('ryzen','Ryzen_to_NAS')]:
        tx = bi['endpoints'][endpoint]['tx']
        g = {k:[edge[k] for edge in tx['edges']] for k in ('snd_wnd','snd_mss')}
        dual[label] = dict(sender(tx['tcp'], g, ''), peer_host_probes=tx['host']['TCPLossProbes'],
                           receiver_MiB_s=flow['directions'][endpoint]['receiver']['body_mib_s'])

    asym_kit = load('asym-01-phy/v2/manifest.json', CAND)['firmware_reference']
    asym = []
    for r in load('asym-01-phy/v2/samples.json', CAND)['rows']:
        if 'tcp' not in r:
            continue
        tx = r['tcp']['sender']
        asym.append(dict(sender(tx['delta'],tx['gauges']), **frame(r['frame']),
                         **pick(r,'mode full_match delivered_MiB_s gap_ms process_ms_MiB')))
    ports = {}
    for r in load('eth06/turn84-v1/plateau-84a.json')['rows']:
        check(r['tx']['tcp']['bytes_acked'] == r['rx']['tcp']['bytes_received'] ==
              r['size_B'] == 256 * 1024**2, 'ETH06 payload')
        ports[r['id']] = dict(pick(r, 'port role receiver sender receiver_ooo size_B'),
                             sender_mss=r['tx']['mss'], receiver_body_MiB_s=r['rx']['body_MiB_s'],
                             **pick(r['tx']['tcp'], 'total_retrans dsack_dups total_rto bytes_retrans'))
    switch = []
    for order in ('off01','off02'):
        for r in load('phy01/v1/'+order+'.json')['rows']:
            tx, rx = r['tx']['tcp'], r['rx']['tcp']
            check(tx['bytes_acked'] == rx['bytes_received'] == 32*1024**2
                  and tx['segs_in'] == rx['segs_out'] and tx['data_segs_in'] == 0, 'PHY01')
            switch.append(dict(pick(r, 'peer irq'), order=order, reverse=tx['segs_in'],
                               **pick(tx, 'data_segs_out total_retrans total_rto')))
    ctl = {}
    for key, r in h3['ge0'].items():
        if key.startswith('supervise-') and r['profile'] == 'ref':
            ctl[key] = dict(pick(r, 'mode mib steady_MiB_s p99_ns over2ms process_ms_MiB frame_ms_MiB'),
                            total_retrans=r['sender']['total_retrans'],
                            **pick(r['counts'], 'GE0_irq NET_RX softirq_ticks'))
    return dict(i3_direct_GE1_FULL_256_MiB=dict(rows=rows, by_ring=groups, by_mode=modes,
                combined=totals(rows)), earlier_GE1_error_excluded=error,
                GE0_duplex_free_256_MiB_each=dual, GE0_ASYM_RX84_256_MiB=asym,
                PHY01_TX_R8000_GE0_MTU1500_4MiBs=switch,
                ETH06_84a_by_port=ports,
                ASYM_RX84_commit=asym_kit,
                GE0_OPT03_RAM_overlays=ctl, NFS_rewrite=h3['ram_rewrite'])


def pacing(load, h3):
    off = [r for key, r in sorted(h3['ge0'].items()) if key.startswith('ge0-hr-01/')
           and r['mode'] == 'copy' and r['observed'] is None and not r['excluded']]
    check([r['profile'] for r in off] == ['ref','hr','hr','ref'], 'HR order')
    cadence = [dict(pick(r, 'profile delivered_MiB_s process_ms_MiB frame_ms_MiB p99_ns over2ms excess_ns'),
                    **pick(r['sender'], 'total_retrans dsack_dups'), **pick(r['counts'], 'GE0_irq NET_RX softirq_ticks'))
               for r in off]
    obs = load('tx-reclaim-01/v1/observed.json')
    diag = obs['ge0_diag']
    anchored = next(r for r in h3['ge0_flows'] if r['name'].endswith('free-diag-single-tx-02'))
    slow = next(r for r in h3['ge0_flows'] if r['name'].endswith('two-flow-diag-single-tx-01'))
    model = load('asym01/v1/model.json')
    groups = {}
    for case in ('narrow','both','delayed','peer_only','slow','direct8'):
        data = model['cases'][case]
        groups[case] = dict(delta=data['inputs'], results={
            name: pick(data['results'][name], 'MiB_s ack_frames ack_turns largest_release')
            for name in ('REF','NEAR','PORT16','PACE')})
    tso = load('asym01-crediti/v1/credits.json')['tso']
    step = load('mem04/v1/report.json')['budget']['step']['profiles']
    arms = {k:{name:pick(arm['median'],'MiB_s attempts polls tx_task_ms tx_busy_ms tail_ms')
               for name, arm in row['arms'].items() if name in ('auto', '2048')}
            for k, row in step.items()}
    return dict(physical=dict(GE0_RX_COPY_off_256_MiB=cadence,
                              GE0_RX_S1_S9_16_MiB=dict(
                                  pick(diag, 'duration_ns kick_ns_inclusive kicks causes totals'),
                                  rx_only=diag['profiles']['rx_only']),
                              GE0_TX_T0_85=obs['t0_85']['02'],
                              GE0_TX_FREE=anchored['directions']['ge0'],
                              GE0_TX_paced_2_MiBs=slow['directions']['ge0']),
                guest_ARM926_MEM04_TX_4MiB=arms,
                synthetic=dict(ASYM01_TX=dict(defaults=model['defaults'], cases=groups),
                               TSO_32_aligned=tso['shapes']['32-0'],
                               TSO_first_pass=tso['control']))


def controls(load):
    s = load('sim07c/v1/report.json')
    tcp = load('tcp-replay/v1/report.json')
    g5 = s['credit5']['rows']
    by_buffer = {}
    for size in (24576,32768,49152):
        rows = [r for r in g5 if r['rcvbuf'] == size]
        copies = [c for r in rows for c in r['copies']]
        check(len(rows) == 4 and len(copies) == sum(r['retx'] for r in rows), 'G5')
        by_buffer[str(size)] = dict(cases=len(rows), copies=len(copies),
            at_credit=sum(c['end_B'] == c['ack_B'] + c['window_B'] for c in copies),
            at_write=sum(c['write_edge'] for c in copies), dsack_after=sum(c['dsack_after'] for c in copies),
            lengths_B=sorted({c['length_B'] for c in copies}), zero_acks=sum(r['zero_acks'] for r in rows),
            reopen_B=[r['reopen_B'] for r in rows])
    held = [pick(r,'ack_in_ns first_copy_ns ack_out_ns repeated_B drops dsack probes')
            for r in s['guest']['G']['cases'] if r['case']['scenario'] == 'hold']
    read = next(r for r in s['physical']['reads'] if r['read'] == 47)
    b2 = tcp['history']['b2']['window']
    smb = load('mem03-close/v1/aa.json')
    gaps = [max(b-a for a,b in zip(r['sink'],r['sink'][1:])) for r in smb
            if r['nas']['delta']['total_retrans'] == 0]
    trim = load('sim07/v2/tcp.json')['trim']
    feedback = [pick(r,'damp events after_drain_MiB_s background_us drain_steps') for r in
                s['feedback']['rows'] if r['load']==0.999 and r['price']==4 and r['stage']=='cpu'
                and r['selective'] and r['pulse'] and r['read_MiB']==1]
    step = load('mem04/v1/budget.json')['step']['rows']
    first = [pick(r['results'][0], 'begin_snd begin_window begin_cwnd firstbytes')
             for r in step if r['case']['mss']==1448 and r['case']['arm'] in ('48640','48642')]
    burst = s['gro']['clustering']['12057']
    return dict(
        guest_ARM926=dict(A_held_ACK=held, B_G5_effective_rcvbuf_B=by_buffer,
            D_HTTP={k:pick(v, 'retrans zero_payload') for k,v in tcp['http'].items()},
            MEM04_sndbuf_step=first,
            MEM04B_TX=[dict(pick(r,'profile pairs passed'), delta_pct=pick(r['change_pct'],'attempts MiB_s finish_ms'))
                       for r in load('mem04b/v1/report.json')['paired']['confirm']],
            SIM07_ext4_scope=load('sim07/v1/score.json')['transfer_ext4']['interference']),
        physical_NAS_TX=dict(
            C_READ47=dict(read, hole_sizes_B=[r['size_B'] for r in s['gro']['holes']]),
            B2=dict(pick(b2['nas'],'bytes_retrans total_retrans total_rto dsack_dups'),
                    ooo_at_pc=b2['pc']['rcv_ooopack'], data_seg_delta=b2['nas']['data_segs_out']-b2['pc']['data_segs_in']),
            Ryzen_receiver_only=dict(groups=burst['n'], near_192us_pm2=burst['near_2us']['192000']),
            MEM03_SMB=dict(doses=len(smb), max_sink_gap_ns_when_no_retrans=gaps)),
        synthetic=dict(SIM07B_trim_phases=sum(r['phases'] for r in trim),
            SIM07B_gains=sum(r['combined_gain_phases'] for r in trim), SIM07C_extreme=feedback,
            MEM04_deficit=[r for r in load('mem04/v1/report.json')['f6_g13']['deficit'] if r['service']==40],
            MEM04C_nfsd_conditional=load('mem04c/v1/services.json')['conditional_nfsd']))


def report():
    pins = {}
    def load(path, rev=SIM):
        raw = source(path, pins, rev)
        return decode(raw) if path.endswith('.json') else raw

    image = load('smart-final-01/rc2-v1/p1.json', CAND)
    idle = load('sim09/rc2-v1/idle.json')
    check(image['p1'] == idle['p1'] and list(image['delta']) == ['/etc/revival/release'], 'RC2')
    h3 = load('h3-timing/v1/profile.json')
    smart = load('opt-04/final-v1/replay.json')['physical_h3']['long']
    reads = load('h3-timing/v1/storage.json')
    tx = {k:dict(pick(r,'md_kib main_mib'), **pick(r['raw'],'READ_rpc nfs_server_bytes NET_RX irq7042'),
                 **pick(r['metrics'],'step_p99_ns throughput_Bps')) for k,r in reads.items() if k.startswith('single/')}
    receive = load('h3-timing/v1/receive.json')
    result = dict(schema='tcp-credit-history-v1', fit_allowed=False,
        workload=dict(kit=pick(h3,'diag2 dtb notes hz md_kib nfs_max_kib rx rx_us tx tx_us'),
                      release=pick(image,'p1 source version delta'),
                      RC2_idle_pct={k:v['busy_pct'] for k,v in idle['views'].items()},
                      historical_SMART_active=pick(smart,'elapsed_s counts power_cpu_ms_per_probe')),
        physical=physical(load, receive), NFS_READ_opposite_direction=tx, controls=controls(load),
        pacing=pacing(load, receive))
    sums = {}
    for ref, digest in list(pins.items()):
        rev, path = ref.split(':', 1)
        folder, name = path.split('/evidence/')[1].rsplit('/', 1)
        if (rev,folder) not in sums:
            table = source(folder+'/SHA256SUMS.txt', pins, rev)
            sums[rev,folder] = {f:v for v,f in (line.split() for line in table.decode().splitlines())}
        check(digest == sums[rev,folder][name], 'pin '+name)
    return dict(result, sources=pins)
