# SPDX-License-Identifier: GPL-2.0
"""TX-RECLAIM-01. Riduzione da oggetti Git locali e ricevuta GE1 filtrata."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

CAND = '9a8e73e16184e16a1b5879b95654eea0cff85bab'
SIM = 'e0ba53ce487a574b799afbabcc3443068ab82e2b'
T0 = 'eb35ccf16efa2e04158308a12a4e84e40891f037'
HR = 'wiki/docs/testing/evidence/hr-softirq-01/'
RING = '32ac9874ee041d58bc73e54ec7714f5bf17f6b01'
GE1 = {'report.json': '88a98eb434a6096f2b71b77beeb8129e788c6ecac88f2abbb726e08e5853ec6e',
       'samples.json': 'bc49ed35fda08f8b2df1c393516e1236589824cd14e81f37ca1bebc80fd42519'}


def check(condition, name):
    if not condition:
        raise ValueError(name)


def git(rev, path, pins):
    data = subprocess.check_output(['git', '--no-replace-objects', 'show', rev+':'+path],
                                   env=dict(os.environ, GIT_NO_LAZY_FETCH='1'))
    pins[rev+':'+path] = sha256(data).hexdigest()
    return data


def hist(h):
    check(len(h) == 8 and all(type(x) is int and x >= 0 for x in h), 'histogram')
    return dict(exclusive=h, collections=sum(h), E=h[1]+h[3]+h[5]+h[7],
                T=h[2]+h[3]+h[6]+h[7], ET=h[3]+h[7], R_without_T=h[4]+h[5])


def t0(history, banks):
    result = {}
    for i in (2, 6, 7, 11):
        b = banks['windows'][i-1]
        bank = b['bank']
        t = bank['totals']
        check(b['status'] == 'complete' and bank['schema'] == 't0-h3-v4' and
              not bank['lost'] and not bank['fit_allowed'] and
              f"{i:02} {bank['page_sha256']}" in history, 'bank')
        points = {}
        for tag in ('IRQ', 'NAPI'):
            row, = re.findall(rf'^{i:02}\s+.*?\b{tag}\s+([0-9 ]+)$', history, re.M)
            points[tag] = hist(list(map(int, row.split())))
        check(points['IRQ']['collections'] == bank['irq_entries'] and
              points['NAPI']['exclusive'][0] == t['complete'] and
              t['polls'] == bank['seen'] == t['repoll'] + t['complete'], 'totals')
        keys = ('polls repoll kicks tx_desc rx_desc xmit ie_normal ie_missing_skb ie_forced '
                'tso stops wakes reclaim_owned reclaim_empty').split()
        result[f'{i:02}'] = dict(case=b['case'], causes=points, bank={k:t[k] for k in keys},
                                stride=bank['stride'], sampled=bank['saved'], outer_irq=b['outer_irq'],
                                metrics=b['metrics'], source_sha256=bank['page_sha256'])
    return result


def decode_ge0(capture):
    # Processo separato, moduli ABI2 della candidata fissata. Nessun input eseguibile dalla traccia.
    import physical
    import events
    import trace
    import reclaim
    turn = capture['turns']['ge0-01']
    item = turn['doses'][1]
    check(turn['stderr'] and not turn['complete'] and item['profile']=='obs'
          and item['rx']['mib']==16 and item['rx']['mode']=='copy', 'scope')
    h, rows = trace.unpack(physical.restore(item['trace']))
    check(h['mask']==963 and h['mode']==1, 'profile')
    (port, nic), = events.nic_counts(rows, lost=h['lost']).items()
    (p, report), = reclaim.report(rows, lost=h['lost'])['ports'].items()
    check(p == port and report['totals']['tx_reclaimed']==nic['work']['tx_reclaimed'], 'S9')
    points = {}
    for tag in ('irq', 'poll'):
        c = nic[tag]
        points[tag] = hist([c[f'combination_{i}'] for i in range(8)])
        check(points[tag]['collections'] == c['collections'], 'other causes')
    kicks = nic['kicks']
    elapsed = [ns-events.decode(g,e,args)['start_ns'] for ns,_,g,e,args in rows if (g,e)==(1,16)]
    check(len(elapsed)==kicks['calls'], 'kick')
    return dict(diagnostic_only=True, mask=h['mask'], events=h['count'], lost=h['lost'],
                duration_ns=h['end']-h['start'], causes=points, work=nic['work'],
                kick_ns_inclusive=sum(elapsed), kicks={k:kicks[k] for k in ('calls',*events.KICKS)},
                totals=report['totals'], profiles=report['by_profile'],
                reasons=report['overlapping_reasons'], right_edge=report['right_edge'])


def ge0(pins):
    with tempfile.TemporaryDirectory() as tmp:
        for module in 'physical continuity dispatch periodic trace distribution events reclaim'.split():
            path = 'tools/hr-softirq-01/'+module+'.py'
            (Path(tmp)/(module+'.py')).write_bytes(git(CAND, path, pins))
        code = ("import sys,json; sys.path[:0]=sys.argv[1:]; "
                "from reduce import decode_ge0; print(json.dumps(decode_ge0(json.load(sys.stdin))))")
        return json.loads(subprocess.check_output(
            [sys.executable,'-I','-B','-c',code,tmp,str(Path(__file__).resolve().parent)],
            input=git(CAND, HR+'v2/ge0.json', pins)))


def ring(pins, directory=None):
    def read(name):
        path = HR+'ge1-v2/'+name
        blob = git(RING, path, pins)
        if name=='report.json':
            # Il rapporto definitivo aggiunge quattro campi. Riprodurre il
            # precedente mantenendo l'ordine originale delle chiavi numeriche.
            extra = ('fc_sent','good_fc_received','sender_drain','nas_ooo')
            previous = json.loads(blob, object_hook=lambda d:{k:v for k,v in d.items() if k not in extra})
            old = (json.dumps(previous,separators=(',',':'))+'\n').encode()
        else:
            old = blob
        check(sha256(old).hexdigest()==GE1[name], name)
        if directory:
            check((directory/name).read_bytes() in (blob,old),'external GE1')
        return json.loads(blob)
    samples, report = read('samples.json'), read('report.json')
    check(samples['mode']=='REF' and samples['same_boot'] and samples['tx_ring']==512, 'REF')
    data = []
    for side in 'ab':
        check(samples[side]['restored'], 'GE1 restore')
        for s, d in zip(samples[side]['rows'], report[side]['doses'], strict=True):
            check(s['readback'] and s['full_match'] and s['drained'] and not s['health_rc'], 'GE1')
            tx, rx = s['sender']['delta'], s['receiver']['delta']
            gaps = [v for i,v in enumerate(s['rx']['gaps'],1) if s['mode']=='free' or i%8]
            p99 = sorted(gaps)[(99*len(gaps)-1)//100]
            check([d[k] for k in ('cap','mode','p99_ns','retrans','dsack','segment_gap','rto')]==
                  [s['cap'],s['mode'],p99,tx['total_retrans'],tx['dsack_dups'],
                   tx['data_segs_out']-rx['data_segs_in'],tx['total_rto']], 'GE1 pair')
            data.append(dict(order=side, **{k:d[k] for k in
                ('cap','mode','primary','p99_ns','retrans','dsack','rto','segment_gap')}))
    check(len(data)==12, 'GE1 count')
    return dict(sources=GE1, s9=False, mib_each=256, rows=data)


def build(directory=None):
    pins = {}
    baseline = git(CAND, HR+'v1/baseline.txt', pins).decode()
    for value in ('clocksource orion_clocksource', 'clockevent orion_event',
                  'netdev_budget 300','netdev_budget_usecs 20000'):
        check('hr '+value in baseline.splitlines(), 'profile')
    check(baseline.count('rx-usecs: 250\ntx-usecs: 0')==2,'moderation')
    for doc in ('hr-softirq-01','opt-03','asym-01-phy'):
        git(CAND, 'wiki/docs/testing/'+doc+'.md', pins)
    git(SIM,'wiki/docs/testing/asym01-crediti.md',pins)
    history = git(CAND,HR+'v1/tx-history.txt',pins).decode()
    banks = json.loads(git(T0,'wiki/docs/testing/evidence/eth06/t0-85-v1/observed.json',pins))
    previous = json.loads(git(SIM,'wiki/docs/testing/evidence/asym01-rx/v1/history.json',pins))
    paired = {k:{f:previous[k][f] for f in ('dose_MiB','body_ns','segments','retrans','MiB_s')}
              for k in ('rx','tx')}
    receipt = json.loads(Path(__file__).with_name('ge1.json').read_bytes())
    check(receipt['sources']==GE1 and len(receipt['rows'])==12, 'receipt')
    check(receipt==ring(pins,directory), 'GE1 receipt')
    receipt['previous_sources'] = receipt['sources']
    receipt['sources'] = {name:pins[RING+':'+HR+'ge1-v2/'+name] for name in GE1}
    return dict(schema='tx-reclaim-observed-v1', fit_allowed=False,
                profile_reference=dict(HZ=100,clocksource='orion_clocksource',clockevent='orion_event',
                    rx_ring=128,tx_ring=512,rx_us=250,tx_us=0,netdev_budget=300,
                    netdev_budget_usecs=20000, H3=dict(tx_credit=64,refill_credit=64,quantum=16),
                    root_candidate=['N256','LCD-EVENT','SUPERVISE C'], HR2ms_promoted=False),
                ge0_diag=ge0(pins), t0_85=t0(history,banks), paired_84a=paired,
                ge1_ref=receipt, sources=pins, exclusive_order=['empty','E','T','ET','R','ER','TR','ETR'],
                unobserved=['pure_ack_timing','rx_cpu_in_tx','tx_irq_savings','last_skb_progress_without_tx_irq'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ring',type=Path,help='directory con i due JSON pubblicabili GE1')
    parser.add_argument('--verify',type=Path,help='risultato da confrontare byte per byte')
    args = parser.parse_args()
    output = json.dumps(build(args.ring),sort_keys=True,indent=2,ensure_ascii=False)+'\n'
    if args.verify:
        check(args.verify.read_bytes()==output.encode(),'observed.json')
    else:
        sys.stdout.write(output)
