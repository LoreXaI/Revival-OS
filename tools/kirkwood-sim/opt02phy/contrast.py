"""Cross-check the measured factorial. Rebuild the table from complete HTTP profiles."""
from statistics import mean
from reducer import HERE, need, json, render
import sys

ROOT = HERE.parents[2]/'wiki/docs/testing/evidence/opt02phy/v1'
ARMS = {(64,128):'A',(256,128):'B',(64,256):'C',(256,256):'D'}


def contrast(dataset):
    out = {}
    for run,profiles in dataset.items():
        for arm in profiles:
            label = ARMS[arm['pipe_KiB'],arm['ra_KiB']]
            app = arm['app']
            cases = {s['mode']:s for s in arm['cases']}
            stream = cases['stream']
            x = stream['clients'][0]
            second = cases['pair']['clients'][1]
            need(x['member_sectors']>=264*2048,'cold')
            need(x['md'][2]==x['member_sectors'],'sector mismatch')
            if 'events' in arm:
                e = arm['events']
                need(e['1']['SF'][0]['ret']==264*(1<<20),'full media')
                need(not any(c['DONE'][0]['fallback'] for c in e.values()),'fallback observed')
                need(not e['7']['DONE'][0]['complete'],'abort observation')
            if 'diag' in stream:
                d = stream['diag']
                need(d['socket_calls']>=d['reads'] and d['read_B']==d['socket_B'],'splice')
                continue
            row = dict(run=run,reads=x['member_reads'],md=x['md'][0],
                merges=sum(y[1] for y in x['members']),sectors=x['member_sectors'],
                irq67=stream['irq67'],retrans=stream['tcp']['RetransSegs'],
                cpu=x['cpu_ms_MiB'],rate=x['MiB_s'],check_ms=x['verify_ns']/1e6,
                hot=cases['hot']['clients'][0]['member_sectors'],
                cold=cases['cold']['clients'][0]['member_sectors'],
                abort=cases['abort']['clients'][0]['member_sectors'],
                second_p95=second['gap_ms'][1],second_max=second['gap_ms'][3],
                second_rate=second['MiB_s'])
            out.setdefault(app,{}).setdefault(label,[]).append(row)
    for app,arms in out.items():
        need(set(arms)==set('ABCD'),'matrix')
        for label,rows in arms.items():
            need(len(rows)==2 and len({x['run'] for x in rows})==2,'replication')
            arms[label] = dict(rows=rows,avg={k:round(mean(x[k] for x in rows),4)
                                              for k in rows[0] if k!='run'})
    return out


if __name__ == '__main__':
    data = contrast(json.loads((ROOT/'http-results.json').read_text()))
    if sys.argv[1:]==['--json']:
        print(render(data),end='')
    else:
        need((ROOT/'contrast.json').read_text()==render(data),'contrast')
        print('app arm reads irq67 CPU_ms/MiB MiB/s reader2_p95_ms reader2_max_ms')
        for app in data:
            for label in 'ABCD':
                r=data[app][label]
                print(app,label,*(r['avg'][k] for k in ('reads','irq67','cpu','rate')),
                      *(tuple(x[k] for x in r['rows']) for k in ('second_p95','second_max')))
