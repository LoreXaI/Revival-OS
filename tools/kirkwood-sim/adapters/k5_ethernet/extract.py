"""Optional archive rebuild. Never execute archive code or copy socket identities."""
import argparse
import csv
from hashlib import sha256
from pathlib import Path
import re

from adapters import physical
from adapters.physical import NS, check
from adapters.physical.extract import Inputs, as_ns, distribution, observed, record, tcp
from dataset import lines
from dataset.rules import decode, public_summary
from . import ETH, HERE, OFFER, PLAN_SHA, ROOT, TABLE_SHA, check_tables, plan, session, tables


def intervals(phases):
    start = phases[0]['start']
    last = start
    for i,p in enumerate(phases,1):
        check(last <= p['start'] < p['end'] and p['seconds']==60, 'phase interval')
        last = p['end']
        yield dict(window=i, start_offset_ns=as_ns(p['start']-start),
                   duration_ns=as_ns(last-p['start']), nominal_s=p['seconds'])


def reduce_session(src, sid, phases, spec, image):
    stem,rx,tx,stop,length = spec
    expect = [(rx,tx)]
    log = src.read(f'c2-{stem}-tcp.log')
    readback = re.findall(r'^coalescence active RX/TX \(us\) (\d+) (\d+)$',log,re.M)
    check('Run '+sid+',' in log and [(int(r),int(t)) for r,t in readback]==expect
          and 'baseline RX/TX (us) 250 0' in log and 'independently verified RX/TX (us) 250 0' in log,
          'coalescence or restore')
    meta = src.obj(sid+'/run.json')
    guard = src.obj(sid+'/irq-guard.json')
    health, = [e['samples'] for e in src.lines(sid+'/events.jsonl') if e['marker']=='watcher-closed']
    check(len(phases)==length and meta['build']=='c2-c0-base' and meta['notes']==image['notes_sha256']
          and meta['vector']==30 and meta['seconds']==60 and tuple(meta['offer_mib_s'])==OFFER
          and health[-1].get('failure')==stop and src.obj(sid+'/cleanup.json')['verified'],
          'run, guard or build')
    peak = max(g.get('irq_per_s',0) for g in guard)
    check(peak < meta['irq_limit'] and all(g['unhandled_state']=='unchanged' and not g['last_changed']
          for g in (guard[:-1] if stop else guard)), 'unexpected IRQ event')
    if stop:
        check(stop=='unhandled-'+guard[-1]['unhandled_state'], 'wrong IRQ stop')
    config = dict(driver_stage='c2',kernel_sha=image['zImage_sha256'],md_profile='idle',
                  instrumentation='c2-c0-base+tcp',rx_budget=64,tx_credit=64,refill_credit=64,
                  rx_usec=rx,tx_usec=tx)
    for i,p in enumerate(phases,1):
        offer = OFFER[i-1]
        span = as_ns(p['end']-p['start'])
        x = record(sid,i,'SMB-encrypted+NFS-'+('8' if offer else 'free'),max(60*NS,span),span,config)
        x['offered_load'] = {'nfs':'8 MiB/s' if offer else 'free'}
        x['context'].update(session_aborted=bool(stop),session_irq_samples=len(guard),
                            session_peak_irq_per_s=peak,irq_limit_per_s=meta['irq_limit'],
                            session_unhandled_changed=bool(stop),
                            session_unhandled_states=[guard[j]['unhandled'] for j in (0,-1)],
                            session_last_changed=guard[-1]['last_changed'])
        w = x['window']
        w['denominators']['client_ns'] = span
        points = src.obj(f'{sid}/telemetry-{i}.json')
        distribution(w,[round(q['ms']*10**6) for q in points if 'ms' in q])
        w['sample_counts']['dashboard_errors'] = len(points)-w['sample_counts']['dashboard']
        diag = src.obj(f'{sid}/tcp-{i}.json')
        if stop:
            w['flags'].append('interrupted_session')
        if stop and i==length:
            check(p['status']=='incomplete' and p['smb']['status']=='interrupted'
                  and span<60*NS and diag['status']=='incomplete','stop evidence')
            x.update(status='guard_stop',stop_reason=stop)
            x['outcome'].update(censored=True,guard_events=[stop])
            w['raw_deltas'].update(unverified_nfs_bytes=p['nfs_bytes'],unverified_smb_bytes=p['smb_bytes'])
            w['missing_reasons'].update(useful_bytes='unverified prefix',cpu_ns='no endpoint',
                                        counters='no endpoint',tcp='interrupted')
        else:
            check(p['status']=='observed' and diag['status']=='observed' and abs(span-60*NS)<NS,'partial')
            observed(x,p)
            x['outcome'].update(guard_events=[])
            tcp(w,diag,p,offer)
        yield x


def rebuild(src):
    frozen = plan()
    old = physical.sessions()
    previous = decode((physical.HERE/'sources.json').read_bytes())['inputs']
    paths = {name:src.read(ROOT.split('v1.91-rc1/')[1]+name+'-windows.tsv',ETH) for name in TABLE_SHA}
    for name in paths:
        check(sha256(paths[name].encode()).hexdigest()==TABLE_SHA[name], 'Git input digest')
    image, = [x for x in csv.DictReader(src.read('images.tsv').splitlines(),delimiter='\t')
              if x['stage']=='c2-c0-base']
    specs = {session(s[0]):(*s[1:],None,6) for s in frozen['series'].values()}
    specs.update({session(code):tuple(s) for code,s in frozen['excluded'].items()})
    specs.update({b+'-'+code:None for b,code in frozen['native'].items()})
    rows, links = [], {}
    for sid,spec in specs.items():
        phases = src.lines(sid+'/phases.jsonl')
        links[sid] = list(intervals(phases))
        if sid not in old:
            rows.extend(reduce_session(src,sid,phases,spec,image))
    for k,v in src.digests.items():
        if k in previous:
            check(v==previous[k], 'v1 acquisition changed')
    check_tables(tables(),physical.observations()+rows,links)
    blob = lines(rows)
    manifest = dict(commit=ETH,plan_sha256=PLAN_SHA,tables=TABLE_SHA,
                    additions_sha256=sha256(blob).hexdigest(),inputs=src.digests,intervals=links)
    public_summary([manifest,rows])
    return manifest,blob


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive',type=Path)
    parser.add_argument('repo',type=Path)
    args = parser.parse_args()
    manifest,data = rebuild(Inputs(args.repo,args.archive))
    check(manifest==decode((HERE/'sources.json').read_bytes())
          and data==(HERE/'additions.jsonl').read_bytes(), 'archive verification')
    print('Verified',len(manifest['inputs']),'source files and',len(data.splitlines()),'new windows')
