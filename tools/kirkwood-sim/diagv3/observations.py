"""Evidence for Kirkwood H3. Git inputs only, no connected target."""
import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from dataset import Campaign, decode, validate
from txreclaim01.observed.reduce import git
from .timing import check

CAND = 'ff6535189231f2512b7b38a7a6cff19425bc1d5a'
SIM = 'ed5657d4cabb05bca1d1e76bd13b06fa9e379d13'
RX = 'f277578916f8d14a10e753af4225c963b1e5c620'
EVIDENCE = 'wiki/docs/testing/evidence/'
HR = 'hr-softirq-01/'
OPT = 'opt-03/'
TOOLS = {HR: 'physical trace events distribution reclaim dispatch continuity periodic idle_cpu',
         OPT: 'loaded family idle idle_report fallback supervision/fixture lcd_replay'}


def source(path, pins, rev=CAND):
    return git(rev, EVIDENCE+path, pins)


def ethernet(pins, current=None):
    with tempfile.TemporaryDirectory() as work:
        for directory, files in TOOLS.items():
            for leaf in files.split():
                name = 'tools/'+directory+leaf+'.py'
                dest = Path(work, name)
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(git(CAND, name, pins))
        for name, path in dict(hr=HR+'v2/ge0', lcd=OPT+'lcd-v1/runs', load=OPT+'load-v1/ge0',
                               review=OPT+'load-v1/report', idle=OPT+'cpu-v1/samples').items():
            data = source(path+'.json', pins)
            if name == 'idle' and current is not None:
                data = update_idle(data, current, pins)
            Path(work, name).write_bytes(data)
        return decode(subprocess.check_output([sys.executable, '-I', '-B',
                      Path(__file__).with_name('decode_h3.py').resolve()], cwd=work))


def update_idle(old, current, pins):
    """Accept only the one requested new window, with explicit provenance."""
    raw = Path(current).read_bytes()
    receipt = decode(raw)
    baseline = decode(old)
    check(set(receipt) == {'p1', 'supervisor', 'samples'} and receipt['p1'] == ORDINARY
          and receipt['supervisor'] == '78cc266f', 'idle identity')
    data = receipt['samples']
    check(data['ordinary']['closed'] is not None and
          dict(data, ordinary=baseline['ordinary']) == baseline and data['ordinary']['open'] is None,
          'idle history or view')
    pins['receipt:closed'] = sha256(raw).hexdigest()
    return json.dumps(data).encode()


ORDINARY = 'bfbc1f3f0bfc10fc9ff207bb485934a61af4394a116b252335ed2ffcb13caebe'


def profiles(pins):
    def get(path, rev=CAND):
        return decode(source(path+'.json', pins, rev))
    base = get('raid1-bbl-02/phy-v1/installation')
    activation = get('raid1-bbl-02/phy-v1/activation')
    tx = get('diag-v3/grow512/pair', SIM)
    rx = get('diag-v3-rx/v2/receipt', RX)
    hr = get(HR+'v1/diag')
    tx0 = get(HR+'diag-tx-v1/identity')
    check(base['p1'] == ORDINARY and activation['commit'].startswith('8a5b391b')
          and base['kernel'] == rx['return_notes'] and base['fdt'] == tx['dtb'] == rx['dtb']
          and tx['ethernet'] == tx0['artifacts']['obj/drivers/net/ethernet/marvell/mv643xx_eth.o']
          and tx['rootfs'] == rx['return_rootfs'] != rx['rootfs']
          and tx['rollback'] == rx['rollback'] and tx['p1'] == hr['p1'] != ORDINARY,
          'profile mismatch')
    bbl = activation['members']
    check([m['role'] for m in bbl] == [0, 1] and all(
        m['checksum_ok'] and m['bbl'] == 'provisioned_empty' and m['bbl_reserved_sectors'] == 8
        and m['bbl_offset_sectors'] == -8 and m['feature_map'] == 0 for m in bbl), 'BBL')
    kits = {}
    for kit, prefix in ((tx, 'bc4eb77a'), (rx, '06382653')):
        check(kit['receipt'].startswith(prefix) and kit['physical_authorization'] is False,
              'offline profile')
        kits[kit['profile']] = {k: kit[k] for k in (
            'notes','p1','rootfs','rollback','receipt','physical_authorization')}
        kits[kit['profile']].update(return_p1=kit.get('return_p1', kit['p1']),
                                     rootfs_change=kit['rootfs'] != tx['rootfs'])
        check(kits[kit['profile']]['return_p1'] != ORDINARY, 'review return compatibility')
    return dict(candidate=CAND, runtime=activation['commit'], p1=base['p1'], notes=base['kernel'],
                dtb=base['fdt'], md_kib=128, bbl_at_activation=[m['bbl'] for m in bbl],
                nfs_max_kib=256, rx=128, tx=512, rx_us=250, tx_us=0, hz=100,
                diag2=dict(p1=hr['p1'], notes=hr['artifacts']['notes']), kits=kits,
                fit_allowed=False, cpu_cycles=None)


def post_read(b, tail):
    """Right-hand frame only. Never extrapolate this to a standby baseline."""
    ticks = [y-x for x,y in zip(b['cpu'][:8], tail['cpu'][:8], strict=True)]
    raw = {k: tail[k]-b[k] for k in ('NET_RX', 'NET_TX', 'irq7042', 'retrans')}
    check(len(ticks) == 8 and min(ticks) >= 0 and sum(ticks) > 0 and min(raw.values()) >= 0,
          'post-read counters')
    return dict(raw, busy_ticks=sum(ticks[k] for k in (0,1,2,5,6)), total_ticks=sum(ticks),
                iowait_ticks=ticks[4], idle_ticks=ticks[3], softirq_ticks=ticks[6])


def storage(pins):
    data = {}
    for series, names in [('local', ['local', 'stop16x64']), ('nfs', ['single', 'tandem'])]:
        folder = 'raid1-read-phy/'+series+'-v1/'
        table = list(csv.DictReader(StringIO(source(folder+'doses.tsv', pins).decode()), delimiter='\t'))
        for name in names:
            rows = decode(source(folder+name+'.json', pins))['rows']
            subset = [r for r in table if r['profile'] == name]
            nfs = series == 'nfs'
            check(len(rows) == len(subset) == (6 if nfs else 8), 'dose count')
            for i, (row, t) in enumerate(zip(rows, subset)):
                if nfs:
                    a, b, tail = row['frames']
                    cap, steps = row['md_KiB'], row['step_ns']
                    check(t['valid'] == 'PASS' and cap == row['md_return_KiB'], 'NFS admission')
                else:
                    a, b, tail = row['pre'], row['end'], row['stable']
                    cap, steps = row['ra_before'], row['reader']['step_ns']
                    check(t['status'] == 'valid' and cap == row['ra_after'] and row['restored'],
                          'local admission')
                main = 16 if name == 'stop16x64' else 264
                check(cap == int(t['md_KiB']) and len(steps) == main and min(steps) > 0
                      and abs(main*1e9/sum(steps)-float(t['MiB_s'])) < 0.00006, 'dose scope')
                ticks = [y-x for x,y in zip(a['cpu'][:8], b['cpu'][:8], strict=True)]
                busy = sum(ticks[j] for j in (0, 1, 2, 5, 6))
                check(len(ticks) == 8 and min(ticks) >= 0 and
                      abs(busy*10/main-float(t['busy_ms_MiB' if nfs else 'global_ms_MiB'])) < 0.00006,
                      'CPU envelope')
                raw = {k: b[k]-a[k] for k in ('NET_RX','NET_TX','irq_kirkwood','retrans')}
                raw.update({'frame_'+k+'_ticks': v for k,v in zip(
                    'user nice system idle iowait irq softirq steal'.split(), ticks)})
                for member in ('rd0','rd1'):
                    for j, unit in ((0,'reads'), (2,'sectors')):
                        raw[member+'_'+unit] = tail['disk'][member][j]-a['disk'][member][j]
                raw['irq7042'] = b['irq7042'] - a['irq7042']
                extra = (raw['rd0_sectors']+raw['rd1_sectors'])/2-int(t['useful_MiB'])*1024
                check(min(raw.values()) >= 0 and extra == float(t['extra_KiB']) and
                      raw['irq7042'] == int(t['IRQ7042' if nfs else 'irq7042']) and
                      raw['rd0_reads']+raw['rd1_reads'] == (int(t['member_reads']) if nfs else
                      int(t['rd0_reads'])+int(t['rd1_reads'])), 'storage counters')
                if nfs:
                    fc = row['nfs']['filecache']
                    check(fc['compatible'] and not fc['dimostra_f_ra'], 'NFSD scope')
                    raw.update(READ_rpc=int(t['READ_rpc']), nfs_server_bytes=row['nfs']['bytes']['server_read'],
                               filecache_hits=fc['delta']['cache hits'], filecache_alloc=fc['delta']['allocations'])
                    check(raw['READ_rpc'] == raw['filecache_hits'] + raw['filecache_alloc'],
                          'file cache scope')
                data[name+'/'+str(i)] = dict(md_kib=cap, main_mib=main, dose=t.get('arm',t.get('lot')),
                    metrics=dict(frame_busy_ms_MiB=busy*10/main, extra_kib=extra,
                                 first_ns=steps[0], step_p99_ns=sorted(steps[1:])[(99*(main-1)-1)//100],
                                 throughput_Bps=round(main*1048576*1e9/sum(steps))),
                    span_ns=sum(steps), raw=raw, post=post_read(b, tail))
    return data


def background(pins):
    result = {}
    for kind, file in [('shell','idle-v1/report'), ('native','ram-v1/native-report')]:
        traces = decode(source(OPT+file+'.json', pins))['traces']
        result[kind] = [dict(children=c['children'], elapsed_ns=c['elapsed_ns'], **c['total']['body'])
                        for trace in traces for c in trace['cycles']]
        check(len(result[kind]) == 2, 'whole cycles')
    result['lcd'] = {k: [dict(wakes=d['wakes'], near_310=d['near_310'],
                              duration_ns=d['duration_ns'], residual_ns=d['family']['residual_ns'])
                         for d in series]
                     for k, series in decode(source(OPT+'ram-v1/lcd-report.json', pins)).items()}
    return result


def rx_controls(pins):
    """Keep initial H3, host ownership checks and ARM926 pressure separate."""
    asym = decode(source('asym-01-phy/v2/samples.json', pins))
    rows = asym['rows'][4:]
    check([r['mode'] for r in rows] == 'full copy trunc splice splice trunc copy full'.split(),
          'ASYM order')
    tcp = []
    for r in rows:
        check(r['timing_eligible'] and r['full_match'] == (r['mode'] == 'full') and
              abs(256000/r['elapsed_ms']-r['delivered_MiB_s']) < 1e-6, 'ASYM transfer')
        f = r['frame']
        tcp.append(dict(mode=r['mode'], elapsed_ns=round(r['elapsed_ms']*1e6),
                        process_ms_MiB=r['process_ms_MiB'], frame_busy_ticks=f['busy_ticks'],
                        frame_softirq_ticks=f['softirq_ticks'], frame_irq=f['irq']['30'],
                        NET_RX=f['softirq']['NET_RX'], NET_TX=f['softirq']['NET_TX']))
    nfs = decode(source('asym-01-phy/v3/nfs02-results.json', pins))['cases']
    check(nfs[0]['xdr_prefix_B'] == 128 and [r['case'] for r in nfs] ==
          ['single','new','truncate','extend','rewrite'], 'NFS02')
    writes = []
    for r in nfs:
        rpc = r['transfer_rpc']
        writes.append(dict(case=r['case'], useful_bytes=r['bytes'],
                           elapsed_ns=round(r['write_fsync_ms']*1e6), fsync_ns=round(r['fsync_ms']*1e6),
                           writes=rpc['WRITE']['operations'], commits=rpc['COMMIT']['operations']))
    folder = 'diag-v3-rx/v2/'
    dma = decode(source(folder+'dma.json', pins, RX))['host']
    check(dma['full']['counters'] == dma['prefix']['counters'] and
          dma['transitions']['maps'] == dma['transitions']['unmaps'], 'CB128 coverage')
    pressure = decode(source(folder+'pressure.json', pins, RX))
    controls = {order: [dict(mode=x['mode'], rounds=x['rounds'], held_B=x['held_B'],
                            after_disarm_kib=x['mem_KiB']['MemAvailable'][-1], **x['vm_delta'])
                        for x in run['passes']] for order,run in pressure['runs'].items()}
    return dict(asym=tcp, copies=asym['copies'], tmpfs=writes, guest_pressure=controls,
                host_cb128=dict(transitions=dma['transitions'], counters=dma['full']['counters']))


def collect(current=None):
    pins = {}
    report = dict(profile=profiles(pins), background=background(pins), storage=storage(pins))
    report['rx_controls'] = rx_controls(pins)
    report['early_physical'] = decode(source('raid1-read-01/v1/physical.json', pins, SIM))['cold_RA02']
    guest = decode(source('raid1-read-01/v1/results.json', pins, SIM))
    report['guest_only'] = {name: {r['setting']: {k: r['stream'][k] for k in (
        'guest_busy_ms_MiB','member_reads','reads_nfs')} for r in guest[name]}
                            for name in ('base','reverse')}
    report['ge0_flows'] = decode(source(HR+'ge0-v1/report.json', pins))
    report['ge1'] = {}
    for version in ('ge1-v1','ge1-v2'):
        groups = decode(source(HR+version+'/report.json', pins))
        for order in (['first'] if version == 'ge1-v1' else ['a','b']):
            series = groups if order == 'first' else groups[order]
            for i, d in enumerate(series['doses']):
                key = f'{order}/{i}'
                row = {k: d[k] for k in ('mode','delivered_MiB_s','process_ms_MiB',
                                         'retrans','dsack','host_loss_probes','rto','primary')}
                q = d['receiver'][d['primary']]
                row.update(n=q['n'], p99_ns=q['p99_ns'], ring=d.get('cap',128),
                           frame_irq=d.get('frame_irq31', d.get('irq31')),
                           excluded=d.get('formal','admitted') != 'admitted')
                report['ge1'][key] = row
    nfs = decode(source(HR+'nfs-v1/report.json', pins))['02']
    check(nfs['qualified'] and nfs['write']['mountstats']['data']['operations'] == 257, 'rewrite')
    report['ram_rewrite'] = {k: nfs['write'][k] for k in
                             ('wall_ns','before_fsync_ns','fsync_ns','wall_MiB_s')}
    report.update(ethernet(pins, current))
    check(len(report['receive']) == 30 and sum(d['excluded'] for d in report['receive'].values()) == 4,
          'GE0 split')
    check(len(report['ge1']) == 14 and report['ge1']['first/1']['excluded'], 'GE1 split')
    check(sum(d['observed'] is not None for d in report['receive'].values()) == 8,
          'probe coverage')
    return report, pins


def dataset_for(report):
    """Descriptive physical records only. Derived scheduling scenarios stay outside."""
    c = Campaign()
    profile = report['profile']

    def add(source_name, key, work, raw, metrics, *, mode='off', n=None, quantile=None,
            span=None, md=None, reason=None, context=None, diag=True):
        session, i = key.split('/')
        scenario = dict(family_id='h3-'+source_name, workload=work,
                        hardware_revision='TS-419P+ 88F6282', topology={'cores': 1},
                        offered_load={}, arrival_model='observed_aggregate', duration_ns=span)
        config = dict(driver_stage='H3', instrumentation=mode, md_profile=md)
        if diag:
            config.update(rx_budget=64, tx_credit=64, refill_credit=64, tx_usec=0, rx_usec=250)
        assumptions = dict(source='v1/manifest.json', series=source_name, window=key, fit_allowed=False, **(context or {}))
        if diag:
            assumptions.update(profile['diag2'])
        run = dict(source_kind='physical', session_id=source_name+'-'+session, split='train',
                   replica=int(i), status='incomplete' if reason else 'success', stop_reason=reason,
                   coverage_ns=span, formula_version='h3-1', assumptions=assumptions)
        w = dict(window_id='w0', start_ns=0 if span else None, end_ns=span,
                 raw_deltas=raw, metrics=metrics, flags=['aggregate','unmatched_intervals'])
        if span is None:
            w['missing_reasons'] = {'interval': 'aggregate only'}
        if quantile:
            w.update(percentile_method='nearest-rank', sample_counts={quantile:n})
        c.add(scenario, config, run, [w], [dict(censored=bool(reason))])

    controls = report['rx_controls']
    for i, d in enumerate(controls['asym']):
        add('asym', f'GE0/{i+4}', 'ge0-'+d['mode'],
            {k:d[k] for k in ('frame_busy_ticks','frame_softirq_ticks','frame_irq','NET_RX','NET_TX')},
            dict(process_ms_MiB=d['process_ms_MiB'], throughput_Bps=round(256*1048576*1e9/d['elapsed_ns'])),
            span=d['elapsed_ns'], mode='RX84', diag=False)
    for i, d in enumerate(controls['copies']):
        add('asym', f'copies/{i}', 'copy-'+d['mode'],
            {k:d[k] for k in ('minflt','nivcsw','nvcsw')},
            dict(process_ns=d['cpu_ns'], process_ms_MiB=d['cpu_ns']/16e6),
            span=d['wall_ns'], mode='ARM-copy', diag=False, context=dict(mib=16))
    for i, d in enumerate(controls['tmpfs']):
        add('asym', f'tmpfs/{i}', 'tmpfs-'+d['case'], dict(writes=d['writes'], commits=d['commits']),
            dict(fsync_ns=d['fsync_ns'], throughput_Bps=round(d['useful_bytes']*1e9/d['elapsed_ns'])),
            span=d['elapsed_ns'], mode='NFS02', diag=False, context=dict(useful_bytes=d['useful_bytes']))
    for key, d in report['receive'].items():
        t = d['observed']
        raw = dict(frame_irq=d['counts']['GE0_irq'], frame_busy_ticks=d['counts']['busy'],
                   frame_softirq_ticks=d['counts']['softirq_ticks'], frame_net_rx=d['counts']['NET_RX'],
                   frame_net_tx=d['counts']['NET_TX'], retrans=d['sender']['total_retrans'],
                   dsack=d['sender']['dsack_dups'], rx_discard=d['discard'], over2ms=d['over2ms'])
        metrics = dict(throughput_Bps=round(d['delivered_MiB_s']*1048576),
                       steady_Bps=round(d['steady_MiB_s']*1048576), gap_p99_ns=d['p99_ns'],
                       excess_ns=d['excess_ns'], process_ms_MiB=d['process_ms_MiB'],
                       frame_busy_ms_MiB=d['frame_ms_MiB'])
        if t:
            raw.update(trace_events=t['events'], trace_cycles=t['cycle_to_last_check']['n'],
                       trace_net_rx=t['net_rx']['n'])
            metrics.update(steady_net_rx_ns=t['steady']['net_rx_ns'], steady_span_ns=t['steady']['span_ns'])
            if t['driver']:
                raw.update(trace_polls=t['driver']['poll']['n'], trace_kicks=t['driver']['kick']['n'])
        if d['family']:
            metrics['family_residual_ns'] = d['family']['family']['residual_ns']
        add('receive', key, 'ge0-'+d['mode'], raw, metrics, span=d['elapsed_ns'],
            mode=dict(profile=d['profile'], mask=t['mask'] if t else 0),
            reason='stderr' if d['excluded'] else None, quantile='gap', n=16*d['mib']-1,
            context=dict(mib=d['mib'], control=d['control']))
    for key, d in report['ge1'].items():
        add('ge1', key, 'ge1-full-'+d['mode'],
            {k:d[k] for k in ('retrans','dsack','rto','frame_irq','host_loss_probes')},
            dict(throughput_Bps=round(d['delivered_MiB_s']*1048576),
                 gap_p99_ns=d['p99_ns'], process_ms_MiB=d['process_ms_MiB']),
            quantile='gap', n=d['n'], context=dict(ring=d['ring'], scope=d['primary']),
            reason='excluded-post' if d['excluded'] else None)
    for i, turn in enumerate(report['ge0_flows']):
        for sender, x in turn['directions'].items():
            add('ge0_flows', f'{sender}/{i}', 'ge0-'+('tx' if sender == 'ge0' else 'rx'),
                dict(return_controls=x['return_no_payload'], **{k:x[k] for k in (
                    'retrans','dsack','rto','ooo','data_in','data_out')}),
                dict(receiver_body_Bps=round(x['receiver']['body_mib_s']*1048576),
                     sender_body_Bps=round(x['sender']['body_mib_s']*1048576)),
                context=dict(turn=turn['name'], simultaneous=len(turn['directions']) == 2))
    for key, d in report['storage'].items():
        add('storage', key, key.split('/')[0], d['raw'], d['metrics'], span=d['span_ns'],
            quantile='step', n=d['main_mib']-1, md='md'+str(d['md_kib']),
            context=dict(main_mib=d['main_mib'], dose=d['dose']))
    for i, d in enumerate(report['early_physical']):
        add('early_physical', f'RA02/{i}', 'cold-128MiB',
            dict(irq7042=d['irq7042'], rd0_reads=d['disks']['rd0']['reads'],
                 rd1_reads=d['disks']['rd1']['reads']),
            dict(throughput_Bps=round(d['MiB_s']*1048576),
                 frame_busy_ms_MiB=d['envelope_busy_ms_MiB'], reader_ms_MiB=d['reader_ms_MiB']),
            mode='RA02', diag=False, md='md'+str(d['RA_KiB']))
    rewrite = report['ram_rewrite']
    add('ram_rewrite','n256/0','tmpfs-rewrite-64MiB+37',
        dict(writes=257), dict(fsync_ns=rewrite['fsync_ns'], before_fsync_ns=rewrite['before_fsync_ns'],
                               throughput_Bps=round(rewrite['wall_MiB_s']*1048576)), span=rewrite['wall_ns'])
    idle = report['idle']
    for name in ('p4_derived_closed', 'c96_open','ordinary_closed'):
        d = idle['ordinary']['closed'] if name == 'ordinary_closed' else idle[name]
        if d:
            add('idle', name+'/0', name, dict(tasks=d['tasks'], **{k+'_ticks':v for k,v in d['ticks'].items()}),
                dict(busy_pct=d['busy_pct'], iowait_pct=d['iowait_pct']),
                span=d['elapsed_cs']*10**7 if 'elapsed_cs' in d else None,
                mode='proc-stat', diag=False, context=dict(p1=ORDINARY) if name=='ordinary_closed' else {})
    return c


def render(obj):
    return (json.dumps(obj, sort_keys=True, indent=2, allow_nan=False)+'\n').encode()


def publish(report, pins, dest, revision, dirty):
    """Emit the portable evidence and its validated Campaign v1 alongside."""
    check(not dest.exists() or not any(dest.iterdir()), 'need an empty directory')
    refs = [dict(path=k, sha256=v) for k,v in sorted(pins.items())]
    meta = dataset_for(report).write(dest/'dataset', git_sha=revision, dirty=dirty,
                                    source_refs=refs, license='GPL-3.0-or-later')
    check(validate(dest/'dataset') == meta, 'dataset round trip')
    folder = dest/'v1'
    folder.mkdir()
    checksums = {}
    for key in ('receive', 'rx_controls', 'storage', 'background', 'idle', 'profile'):
        obj = report[key]
        if key == 'background':
            obj = dict(obj, guest_only=report['guest_only'], early_physical=report['early_physical'])
        if key == 'receive':
            obj = dict(ge0=obj, ge1=report['ge1'], ge0_flows=report['ge0_flows'],
                       ram_rewrite=report['ram_rewrite'])
        data = render(obj)
        (folder/(key+'.json')).write_bytes(data)
        checksums[key+'.json'] = sha256(data).hexdigest()
    manifest = dict(topic='h3-timing', version='v1', code=revision, dirty=dirty, sources=pins,
                    dataset_id=meta['dataset_id'], attachments=checksums, fit_allowed=False,
                    reproduce='tools/kirkwood-sim: python3 -B runner.py h3 NEW_DIR' +
                    (' --closed RECEIPT' if 'receipt:closed' in pins else ''))
    data = render(manifest)
    (folder/'manifest.json').write_bytes(data)
    checksums['manifest.json'] = sha256(data).hexdigest()
    (folder/'SHA256SUMS.txt').write_text(''.join(f'{v}  {k}\n' for k,v in sorted(checksums.items())))
    return meta['dataset_id']


def generate(path, closed):
    revision = subprocess.check_output(['git', 'log', '-1', '--format=%H', '--',
        'diagv3/observations.py','diagv3/decode_h3.py','diagv3/timing.py','runner.py',
        'dataset','schemas/v1.json','txreclaim01/observed/reduce.py'], text=True).strip()
    dirty = bool(subprocess.check_output(['git','status','--porcelain','--','.']))
    report, pins = collect(closed)
    print(publish(report, pins, path, revision, dirty))
