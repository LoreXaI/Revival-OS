"""Evaluate the frozen phase-4 conditional reference on later C2 acquisitions."""
from collections import defaultdict
from statistics import median
import sys

from adapters import physical
from adapters.physical import check
from adapters.physical.calibrate import BY_FRAME, METRICS, fit, frames_per_second, tsv, value
from . import additions, plan, session


def evaluation():
    frozen = plan()
    old = physical.observations()
    model = fit(old)  # fit() selects only cold train/mac, no later series
    index = {session(s[0]):key for key,s in frozen['series'].items()}
    keep = ['1', *frozen['external_validation']]
    groups = defaultdict(dict)
    for x in old + additions():
        s = index.get(x['session'])
        if s in keep and x['status']=='success' and x['context']['cold_start']:
            check(not x['context']['session_aborted'], 'partial session')
            groups[x['load'],s][x['index']] = x
    for (load,s),group in sorted(groups.items()):
        if s=='1':
            continue
        _,_,rx,tx = frozen['series'][s]
        control = groups[load,'1']
        same = group.keys() & control.keys()
        check(same and len(group)>=2, 'missing cold positions')
        for metric in METRICS:
            def predict(x):
                coef = model[load,x['config']['kernel_sha'],metric]
                return coef * (frames_per_second(x) if metric in BY_FRAME else 1)

            values = [value(x,metric) for x in group.values()]
            predicted = [predict(x) for x in group.values()]
            errors = [abs(p-v) for p,v in zip(predicted,values)]
            relative = [e/v for e,v in zip(errors,values) if v]
            pairs = [(value(group[i],metric)-value(control[i],metric),
                      predict(group[i])-predict(control[i])) for i in sorted(same)]
            yield dict(load=load, series=s, rx_usec=rx, tx_usec=tx, metric=metric,
                       n=len(group), measured_min=min(values), measured_median=median(values),
                       measured_max=max(values), predicted_median=median(predicted),
                       mae=sum(errors)/len(errors), n_relative=len(relative),
                       mape_pct=100*sum(relative)/len(relative) if relative else None,
                       pairs_vs_first=len(pairs), opposite=sum(a*b<0 for a,b in pairs),
                       predicted_ties=sum(b==0 for _,b in pairs),
                       observed_ties=sum(a==0 for a,_ in pairs))


if __name__=='__main__':
    tsv(evaluation(),sys.stdout)
