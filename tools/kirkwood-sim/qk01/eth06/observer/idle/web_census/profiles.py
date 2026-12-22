# SPDX-License-Identifier: GPL-3.0-or-later
"""Conditional SYS-01 contrasts. No fitted parameter or access to the target."""
from pathlib import Path
import json
import sys
import statistics as stats


def span(xs):
    return [round(f(xs),5) for f in (min,stats.median,max)]


def project(data):
    base=data['whole_busy_pct']
    tasks=data['tasks_300s']
    shares=data['shares_pct']
    web=data['web']['results']
    tx=data['storage']['summary']
    if not (0 < base < 100 and tasks > 0 and tx['base']['cpu_us_mean'] > 0):
        raise ValueError('invalid anchors')
    def per_cycle(key):
        rows=[r for r in web if r['name']==key]
        if len(rows)!=2 or not all(r['cycles']==8 for r in rows):
            raise ValueError(key)
        return sum(r['inner_ticks'] for r in rows)/16
    ticks={k:per_cycle(k) for k in ('base','mixed','full','events')}
    if any(v<=0 for v in ticks.values()): raise ValueError('ticks')
    watch=(shares['tls']+shares['web'])/100
    tx_ratio=tx['tx']['cpu_us_mean']/tx['base']['cpu_us_mean']
    disc=data['discovery']['results']
    if [r['name'] for r in disc]!=['stock','helper','helper','stock']: raise ValueError('abba')
    if not all(r['tasks']%8==0 for r in disc): raise ValueError('partial refresh')
    delta_tasks=(disc[0]['tasks']-disc[1]['tasks'])/8
    if delta_tasks!=21: raise ValueError('FD fixture')
    disc_ratio=sum(r['cpu_ticks'] for r in disc[1:3])/(disc[0]['cpu_ticks']+disc[3]['cpu_ticks'])
    # Only the successfully observed share of ordinary automatic cycles is replaceable.
    variants={}
    for k,t in ticks.items():
        initial=base*watch/100
        cost=2*initial/(1-initial)
        work=cost*(t/ticks['base'])
        variants[k]=dict(ticks_per_cycle=t,cpu_ratio=round(t/ticks['base'],6),
            proxy_saving_ms_s=round(1000*(initial-work/(2+work)),4),
            recurring_tasks={'base':36,'mixed':24,'full':0,'events':0}[k])
    grid=[]
    for eligible in (0,0.5,1):
        for web_transfer in (0.25,0.5,1):
            for tx_share in (0,0.5,1):
                # Explicit sensitivity to overhead in addition to the evaluator.
                for guards_s in (0,0.1,1):
                    for noise in (0,1,16):
                        initial=base*watch*web_transfer/100
                        work=2*initial/(1-initial)
                        run=work*ticks['events']/ticks['base']
                        # Charge one full check per supplemental wake, up to 16.
                        # Larger bursts fall back to periodic mode.
                        saving=100*eligible*(initial-run*(1+noise)/(2+run))
                        extra=base*shares['storage']/100*tx_share*(tx_ratio-1)+guards_s/10
                        births=eligible*36/(2+work)
                        grid.append(dict(eligible=eligible,web_transfer=web_transfer,tx_share=tx_share,
                            extra_stat_s=guards_s,extra_wakes=noise,
                            busy_pct=[round(x,6) for x in (base,base+extra,base-saving,base-saving+extra)],
                            tasks_s=[round(x,6) for x in (tasks/300,tasks/300+guards_s,
                                      tasks/300-births,tasks/300-births+guards_s)]))
    mid=next(r for r in grid if (r['eligible'],r['web_transfer'],r['tx_share'],r['extra_stat_s'],r['extra_wakes'])==(1,.5,.5,.1,0))
    def band(key,wakes):
        return [span([r[key][i] for r in grid if r['extra_wakes']==wakes]) for i in range(4)]
    return dict(schema='sys01-web-storage-v1',fit_allowed=False,profile_order=['P0','P1','P2','P3'],
                web=variants,storage_evaluator_ratio=round(tx_ratio,6),reference=mid,grid=grid,
                quiet_busy=band('busy_pct',0),quiet_tasks=band('tasks_s',0),burst_busy=band('busy_pct',16),
                discovery_separate=dict(cpu_ratio=round(disc_ratio,6),saved_tasks_18=delta_tasks*18,
                    scheduled_tasks_18=18*(48-delta_tasks),fixed_window_total_general=1242-18*delta_tasks,
                    supervisor_fixture_only=[dict(hits=n,additional_tasks_saved=4*n) for n in (0,18,36)]),
                evaluation=dict(priority='F1111 first, unchanged',block='300 s, natural standby, same NFS status',
                    primary=['P2-P0','P3-P1'],storage=['P1-P0','P3-P2'],
                    interaction='(P3-P1)-(P2-P0)',p0_contemporary=True,
                    retain=['all vetoes','identity','postflight','rollbacks','interruptions'],
                    prohibit=['skip failed checks','fit','historical substitution','blind retry']))


if __name__=='__main__':
    data=json.loads(Path(sys.argv[1]).read_bytes())
    print(json.dumps(project(data),indent=2,sort_keys=True))
