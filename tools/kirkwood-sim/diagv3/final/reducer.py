"""Offline v3 control and service comparisons. No transport or device I/O."""
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import math
import re
import runpy
import struct
import tempfile

from diagv3.timing import check
from . import unified
from txreclaim01.observed.reduce import git

MIB = 1 << 20
OFFSET = 1024*MIB
CAND = '0e5b5064e5a1bcd48c7fad2f4c060167e79d7d52'
BASE = 'wiki/docs/testing/evidence/raid1-read-phy/'
RULES = {
    'local-v1/replay.py': '86614c28e88ebc382ba705aa4792aacac5b6c575580502fd0a5f636a5070be29',
    'nfs-v1/replay.py': 'ffbf92a6a4135a5a52f456a834363a1c40263b897de107225cbbf0610f7c25ff',
    'members-v1/members.py': '2aba01e1dbfb9892bd6574b029fc236147fe9ce2270a0d5ecdaed95e806ee2dd',
}
P1 = 'bfbc1f3f0bfc10fc9ff207bb485934a61af4394a116b252335ed2ffcb13caebe'
NOTES = '4775708f423438f196f7f703d5230c5980a2d6c6eb9cc9b68f766650ea15ed9e'
GEOMETRY = dict(local=264*MIB, single=264*MIB, tandem=264*MIB,
                stop16x64=16*MIB, stop16plus192=16*MIB+192*1024)
STATES = 'version mode hits grant first breaks conflicts other'.split()
ORDER = ['AA1','AA2','REF1','GROW1','GROW2','REF2']
CONTROL = ORDER[:4]+['MD1','MD2']+ORDER[4:]


def natural(v):
    return type(v) is int and v >= 0


def pin(v):
    return isinstance(v,str) and re.fullmatch('[a-f0-9]{64}',v) and v != '0'*64


@lru_cache(maxsize=1)
def rules():
    """Only three SHA-pinned archived programs. No code supplied by the sample."""
    with tempfile.TemporaryDirectory() as d:
        for name, digest in RULES.items():
            raw = git(CAND,BASE+name,{})
            check(sha256(raw).hexdigest()==digest, name)
            dest = Path(d,name)
            dest.parent.mkdir()
            dest.write_bytes(raw)
        local = Path(d,'local-v1/replay.py')
        old = runpy.run_path(str(local))
        nfs = runpy.run_path(str(Path(d,'nfs-v1/replay.py')))
        # Extend only the three whole-MiB checks. n = 16.1875 is exact in binary.
        code = local.read_text()
        for src, dst in [
            ("== r['tail_B'] == 0", "== 0 and r['tail_B'] == 192*1024 and r['tail_ns'] > 0"),
            ('len(t) == n', 'len(t) == 16'),
            ('span == sum(t)', 'span == sum(t) + r["tail_ns"]')]:
            check(code.count(src)==1,'partial MiB adaptation')
            code = code.replace(src,dst)
        local.write_text(code)
        return old['measure'],runpy.run_path(str(local))['measure'],nfs['dose'],old['members']


def unpack(raw):
    if isinstance(raw,bytes):
        check(len(raw)==32,'RA control size')
        raw = list(struct.unpack('<8I',raw))
    check(type(raw) is list and len(raw)==8 and all(natural(x) and x<2**32 for x in raw),
          'RA snapshot')
    v,m,h,g,f,b,c,o = raw
    check(v==3 and m in (0,3) and c in (0,1) and b+g+o<=h and
          (f>=4096 if g else f==0), 'RA counters')
    return dict(zip(STATES,raw))


def status(record, grow, offset=OFFSET, useful=264*MIB):
    """Samples in order. Disarm retains counters, only new activation resets."""
    before, armed, end, off, reopen = map(unpack,record['ra'])
    check(before['mode']==off['mode']==reopen['mode']==0 and
          armed['mode']==end['mode']==(3 if grow else 0), 'mode')
    check(off==reopen and off==dict(end,mode=0), 'unstable tail or controller loss')
    if not grow:
        check(before==armed==end,'REF counters changed')
        return dict(state='reference', stale=end)
    check(all(armed[k]==0 for k in STATES[2:]), 'new arm')
    check(not end['conflicts'], 'BDI conflict')
    first = end['first']-offset//4096 if end['grant'] else None
    state = 'not_exercised' if not end['grant'] else 'granted'
    if end['other'] or (first is not None and not 0<=first*4096<useful):
        state = 'attribution_uncertain'
    return dict(state=state, first_relative_page=first, **end)


def measure(profile, row, cap):
    long, partial, nfs, members = rules()
    useful = GEOMETRY[profile]
    tail = useful%MIB
    tandem = profile=='tandem'
    if profile in ('single','tandem'):
        metrics, floors, facts = nfs(row,cap,tandem)
        a,b,d = row['frames']
        fc = row['nfs']['filecache']
        check(fc['compatible'] is True and fc['dimostra_f_ra'] is False, 'NFSD scope')
        facts.update(filecache=fc['delta'], proves_f_ra=False,
                     mean_READ_B=row['nfs']['bytes']['server_read']/facts['READ'])
        steps = row['step_ns']
    else:
        reader = row['reader']
        check(natural(reader['tail_ns']) and bool(reader['tail_ns'])==bool(tail),'tail time')
        service = (partial if tail else long)(row,cap,useful/MIB,128 if profile=='local' else 64)
        metrics,floors = service['values'],service['floor']
        a,b,d = row['pre'],row['end'],row['stable']
        steps = reader['step_ns']
        facts = dict(tail_ns=reader['tail_ns'], post_pages=reader['post_pages'])
    check(all(natural(t) and t for t in steps), 'step times')
    # The common frame is a NAS interval. The client delivery clock has no
    # shared epoch with it. Never align intermediate steps to server events.
    facts['members'] = members(a['disk'],b['disk'],d['disk'])
    facts['net_and_irq'] = {}
    for key in ('NET_RX','NET_TX','irq7042','irq_kirkwood','retrans'):
        series = [x[key] for x in (a,b,d)]
        check(all(map(natural,series)) and series==sorted(series), 'counter reset '+key)
        facts['net_and_irq'][key] = dict(frame=series[1]-series[0], late=series[2]-series[1])
    median = sorted(steps[1:])[(len(steps)-2)//2]
    facts['steps_after_first_over_2x_median'] = [
        i for i,t in enumerate(steps[1:],2) if t > 2*median]
    facts['scope'] = 'NAS frames and client steps separate; no block issue/completion trace'
    if tandem:
        finish = max(sum(steps),*(sum(steps[:row[key]['trigger_mib']])+row[key]['latency_ns']
                                  for key in ('second','listing')))
        facts['combined_MiB_s'] = 265e9/finish
    return metrics, floors, facts


def dose(profile, item, combined=False):
    check(item['arm'] in CONTROL,'arm')
    grow = item['arm'].startswith('GROW')
    cap = 512 if item['arm'].startswith('MD') else 128
    check(item['md_after_kib']==128 and item['disarmed'] is True and item['drained'] is True
          and item['integrity'] is True and item['exclusive'] is True, 'custody')
    if combined:
        log = unified.dose_log(item)
        item = dict(item,ra=log['ra'])
    else:
        check('rx2r' not in item and 'keeper_log' not in item, 'mixed firmware')
        check(all(type(x) is int for row in item['tx'] for x in row) and item['tx']==[[0,0,0],[0,0,1],[0,0,0]],'TX exclusion')
    check(pin(item['receipt']) and pin(item['boot']) and pin(item['inode']) and
          item['inode']==item['inode_after']==item['target'], 'identity')
    check(item['offset_B']==OFFSET and item['size_B']==5120*MIB,'file')
    if profile=='tandem':
        check(pin(item['second_inode']) and item['second_inode']!=item['inode'],'second inode')
    ra = status(item,grow,useful=GEOMETRY[profile])
    values,floors,facts = measure(profile,item['row'],cap)
    if combined:
        facts['unified'] = log
        if grow and (not ra['hits'] or (ra['grant'] and ra['first_relative_page']<4096)):
            ra['state'] = 'attribution_uncertain'
    # DSACK and TLP are optional, never infer them from aggregate retrans.
    for side in ('client','nas'):
        if side in item.get('tcp',{}):
            check(all(natural(v) or v is None for v in item['tcp'][side].values()),'TCP')
    return dict(arm=item['arm'],ra=ra,receipt=item['receipt'],metrics=values,
                floor=floors, facts=facts,tcp=item.get('tcp'))


def contrast(aa, ref, trial):
    result = {}
    for k in ref['metrics']:
        delta = trial['metrics'][k]-ref['metrics'][k]
        limit = max(abs(aa[0]['metrics'][k]-aa[1]['metrics'][k]),
                    *(r['floor'][k] for r in [*aa,ref,trial]))
        result[k] = dict(delta=delta, limit=limit,
                         beyond=abs(delta)>limit and not math.isclose(abs(delta),limit))
    return result


def reduce_lot(data):
    combined = data.get('firmware') == 'rxra'
    if combined:
        check(unified.PINS is not None and (data['p1'],data['notes'])==unified.PINS,
              'unified pins')
    else:
        check('firmware' not in data and 'admission' not in data and data['p1']==P1 and
              data['notes']==NOTES, 'boot pins')
    profile = data['profile']
    check(profile in GEOMETRY, 'profile')
    items = data['doses']
    check(len(items)==1 or [d['arm'] for d in items] in (ORDER,CONTROL), 'order')
    check(len({d['receipt'] for d in items})==len(items), 'duplicate receipt')
    for key in ['boot','inode']+(['second_inode'] if profile=='tandem' else []):
        check(len({d[key] for d in items})==1, 'mixed '+key)
    rows = [dose(profile,d,combined) for d in items]
    result = dict(profile=profile, rows=rows, physical_authorization=False, fit_allowed=False)
    if combined:
        admission = data.get('admission')
        if admission is not None:
            check(admission['boot']==items[0]['boot'] and pin(admission['receipt']) and
                  all(admission['receipt']!=d['receipt'] for d in items), 'admission')
        logs = [row['facts']['unified'] for row in rows]
        check(all(a['phases_ns']['reopen'] < b['phases_ns']['before']
                  for a,b in zip(logs,logs[1:])), 'overlapping keepers')
        result.update(firmware='rxra', p1=data['p1'], notes=data['notes'], admission=admission,
                      exclusion_observed=admission is not None and
                      unified.exclusion(admission.get('rx2r',{})))
    if len(rows)==1:
        return result
    groups = {r['arm']:r for r in rows}
    pairs = {key:[contrast(rows[:2],groups['REF'+i],groups[key+i]) for i in ('1','2')]
             for key in ('GROW','MD') if key+'1' in groups}
    states = [groups['GROW'+i]['ra']['state'] for i in ('1','2')]
    primary = 'extra_sectors' if profile.startswith('stop') else 'MiB_s'
    if combined and not result['exclusion_observed']:
        finding = 'missing_exclusion_evidence'
    elif 'attribution_uncertain' in states:
        finding = 'attribution_uncertain'
    elif profile=='stop16x64':
        finding = 'unexpected_growth' if 'granted' in states else 'negative_control'
    elif 'not_exercised' in states:
        finding = 'not_exercised_in_both_orders'
    elif primary=='extra_sectors':
        finding = 'tail_increase' if any(r[primary]['beyond'] and r[primary]['delta']>0
                                          for r in pairs['GROW']) else 'inspect_tail'
    elif all(r[primary]['beyond'] and r[primary]['delta']>0 for r in pairs['GROW']):
        finding = 'throughput_signal_only'
    else:
        finding = 'no_repeated_throughput_signal'
    regressions = {}
    for key in ('MiB_s','p95_ms','p99_ms','max_ms','first_ms','busy_ms_MiB','second_ms','listing_ms'):
        if key in pairs['GROW'][0]:
            regressions[key] = [p[key]['beyond'] and (p[key]['delta']<0 if key=='MiB_s'
                                                      else p[key]['delta']>0) for p in pairs['GROW']]
    return dict(result, contrasts=pairs, primary=primary, finding=finding,
                regression_flags=regressions)
