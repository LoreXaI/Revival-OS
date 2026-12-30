"""GE0 DIAG. Riduzione offline, tempi di host distinti."""
from hashlib import sha256
from pathlib import Path
import json
import argparse

PINS = {'single-tx':'769cd7bc03944fbb7bd3084beeae67ca64530c836a7cdd2ec7052d184e999c69',
        'bi':'02920c3f1175cdc3696d281cf642c8e708c02a1f58811553f23c1dfd7c48d4eb'}


def check(test):
    if not test:
        raise ValueError('GE0 receipt')


def collect(root, mode):
    base = root/('hr-softirq-01-ge0-two-flow-diag-'+mode+'-01')
    pins = {}
    def read(name,path):
        blob = path.read_bytes()
        pins[name] = sha256(blob).hexdigest()
        return json.loads(blob)
    u,c,r = [read(k,base/(k+'.json')) for k in ('useful','outer-cpu','result')]
    check(pins['useful']==PINS[mode] and u['integrity'] and r['complete'] and
          r['independent_post'] and r['retired'] and not r['stop'] and not r['reasons'])
    flows = []
    nas = []
    for i,role in enumerate(['tx','rx'] if mode=='bi' else ['tx']):
        f = read(role,base/(base.name+f'-{i+1:02}')/'pair.json')
        s = f['result']
        check(f['status']=='complete' and not f['unconfirmed'] and s['direction']==role.upper()
              and s['MiB']==16 and s['rate_MiB_s']==2 and not s['fit_allowed']
              and all(s[k] for k in ('integrity','rate_match','generator_headroom','receiver_headroom')))
        if mode=='bi':
            check(pins[role]==u['flows'][i]['pair_sha256'])
        else:
            check(s==u)
        d = f['details'][role]
        nas.append(d)
        t = s['tx']['tcp']
        x = s['rx']['tcp']
        check(t['bytes_acked']==x['bytes_received']==2**24 and
              all(f['details']['tx'][edge]['tcp']['snd_mss']==1448 for edge in ('before','after')))
        flows.append(dict(direction=role,nas_cpu_ns=d['cpu_ns'],sender_drain_ns=s['tx']['drain_ns'],
                          max_lag_ns=s['tx']['max_lag_ns'],rx_body_MiB_s=s['rx']['body_MiB_s'],
                          data_sent=t['data_segs_out'],data_received=x['data_segs_in'],
                          reverse_segments=t['segs_in'],reverse_data=t['data_segs_in'],
                          retrans=t['total_retrans'],dsack=t['dsack_dups'],rto=t['total_rto'],
                          bytes_retrans=t['bytes_retrans'],sender_host_probes=s['tx']['global_delta']['TCPLossProbes']))
    a=min((v['before'] for v in nas),key=lambda p:p['begin_ns'])
    b=max((v['after'] for v in nas),key=lambda p:p['end_ns'])
    if mode=='bi':
        check(a['end_ns']<=max(v['before']['begin_ns'] for v in nas)
              and b['begin_ns']>=min(v['after']['end_ns'] for v in nas))
    check(all(v['hz']==100 for v in nas) and c['ge0']['hz']==100)
    return dict(pins=pins,flows=flows,outer_ticks=c['ge0']['ticks'][:8],
                ticks=[y-x for x,y in zip(a['ticks'],b['ticks'],strict=True)],
                bracket_ns=[b['begin_ns']-a['end_ns'],b['end_ns']-a['begin_ns']],
                overlap={label:u['hosts'][key]['overlap_fraction'] for label,key in
                         [('NAS','ge0'),('peer','ryzen')]} if mode=='bi' else {})


def reduce(mode,s):
    check(s['pins']['useful']==PINS[mode])
    check([f['direction'] for f in s['flows']]==(['tx','rx'] if mode=='bi' else ['tx']))
    if mode=='bi':
        check(all(.95<=n<=1 for k in ('NAS','peer') for n in s['overlap'][k]))
    mib=16*len(s['flows'])
    def busy(row):
        check(len(row)==8 and min(row)>=0)
        return sum(row[i] for i in [0,1,2,5,6])*10/mib
    return dict(MiB=mib,inner_ms_MiB=busy(s['ticks']),outer_ms_MiB=busy(s['outer_ticks']),
                process_ms_MiB=sum(f['nas_cpu_ns'] for f in s['flows'])/(mib*1e6))


def run(archive=None):
    rows=json.loads(Path(__file__).with_name('receipts.json').read_bytes())
    if archive:
        check(rows=={m:collect(archive,m) for m in PINS})
    return dict(profile='GE0 DIAG paced 2 MiB/s per flow',fit_allowed=False,
                inputs=rows,results={m:reduce(m,rows[m]) for m in PINS})


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--archive',type=Path)
    cli.add_argument('--verify',type=Path)
    args=cli.parse_args()
    result=json.dumps(run(args.archive),sort_keys=True,indent=2)+'\n'
    if args.verify:
        check(args.verify.read_bytes()==result.encode())
    else:
        print(result,end='')
