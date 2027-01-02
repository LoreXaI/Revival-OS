# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the frozen simulation and its replacement on the same interpreter."""
import ast
import gc
import itertools
from pathlib import Path
import subprocess
from statistics import median
import time
import tracemalloc

BASE = '036cea0a6927993f82b818fc35bfb70dd36907c0'
HERE = Path(__file__).parent


def source(name, old):
    if old:
        return subprocess.check_output(['git','show',BASE+':tools/kirkwood-sim/read04/'+name+'.py'],
                                       text=True,cwd=HERE)
    return (HERE/(name+'.py')).read_text()


def metrics(old):
    body = '\n'.join(source(name,old) for name in ('front','selector','path'))
    nodes = list(ast.walk(ast.parse(body)))
    return dict(lines=len(body.splitlines())-2, statements=sum(isinstance(n,ast.stmt) for n in nodes),
                branches=sum(isinstance(n,(ast.If,ast.IfExp,ast.For,ast.While,ast.comprehension))
                             for n in nodes))


def reference():
    # The immutable simulator baseline is local. No user-provided modules.
    env = dict(__package__=__package__,__name__='v1',__file__=str(HERE/'front.py'))
    exec(source('front',True),env)
    exec(source('selector',True),env)
    return env


def check(old):
    from .selector import choose
    from .front import service
    pair = old['Pair']()
    n = 0
    for left,right,p,q,a,b,t in itertools.product(range(3),range(3),range(3),range(3),
                                                  (None,1,7),(None,1,7),(0,4)):
        pair.reset(t//2)
        pair.next, pair.head, pair.pending = [left*5,right*5],[2,3],[p,q]
        pair.start = [a,b]
        for x in (0,2,3,5,8,10):
            assert pair.choose(x)==choose(x,pair.next,pair.head,pair.pending,t,pair.start)[0]
            n += 1
    k = 0
    for mode,step,pressure,shared in itertools.product(('rr','one'),(0,512,1536,4096),
            (64,16640,20608,83328,None),(False,True)):
        args = dict(lead=step,shared=shared,pressure_at=pressure,cap=110,competitor=True,peer=75)
        assert old['service'](mode,**args)==service(mode,**args)
        k += 1
    return dict(choices=n, extra_runs=k)


def compare():
    from .front import suite
    old = reference()
    result = dict(base=BASE,checks=check(old),before=metrics(True),after=metrics(False))
    for label, fn in [('before',old['suite']),('after',suite)]:
        row=result[label]
        gc.collect()
        tracemalloc.start()
        x=fn()
        row['peak_python_B']=tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        if label=='before':
            first=x
        else:
            assert x==first
    samples={'before':[], 'after':[]}
    for label in ('before','after','after','before')*2:
        gc.collect()
        begin=time.process_time_ns()
        x=(suite if label=='after' else old['suite'])()
        samples[label].append((time.process_time_ns()-begin)/1e6)
        assert x==first
    for label,v in samples.items():
        result[label].update(cpu_ms=v,median_ms=median(v))
    return result


if __name__ == '__main__':
    import json
    if not __debug__:
        raise SystemExit('checks required')
    print(json.dumps(compare(),indent=2))
