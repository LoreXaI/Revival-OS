"""Recheck comparisons and expose the raw two orders, including counterexamples."""
import json
from pathlib import Path
import sys
import hashlib
from unified import extract


def report(path):
    r=extract(path)
    lines=r['observations']
    def entry(label,mode):
        row,=[s.split() for s in lines if s.startswith('PROFILE '+label+' '+mode+' ')]
        return [int(row[i]) for i in (3,4,5,7,8,9,10)]
    assert 'PROFILES-PASS' in lines
    assert all(any(line.startswith('PASS '+tag) for line in lines)
               for tag in ('broad firmware','stale prefix'))
    for mode,cost in [('ref',1306),('learn',502),('builtin',502),('prefix',7),('direct',1)]:
        assert entry('initial',mode)[:4]==[0,7,1,cost]
    for mode in ('prefix','direct'):
        for label,rc in [('stop-0',90),('stop-1',90),('stop-2',91)]:
            assert entry(label,mode)[:3]==[rc,1,0]
        assert entry('short',mode)[:3]==[0,5,1]
        assert entry('energy',mode)[:3]==[0,1,0]
        for label in ('checksum','io'):
            assert entry(label,mode)[0]==4
        for label in ('replace','firmware','unknown'):
            assert entry(label,mode)[3]>=entry(label,'builtin')[3]
    assert entry('unknown','learn')[-1]==0
    for label in ('stale-db','torn','override'):
        assert entry(label,'direct')[3]==entry(label,'builtin')[3]
    c=r['costs']
    r['build']=hashlib.sha256((Path(path)/'test/adaptive').read_bytes()).hexdigest()
    r['limits']='Guest ticks 10 ms including reaped children. Simulated responses. Cache publication and real device timing excluded.'
    r['layout']='PROFILE case mode rc CDB D0 REGEX compiled executed version cache_bytes. Raw timing N ticks tasks elapsed_ms.'
    r['saved_cpu_ms_per_full']={v:round(c['builtin-full']['cpu_ms']-c[v+'-full']['cpu_ms'],3)
                                for v in ('prefix','direct')}
    if any(s.startswith('REBUILD ') for s in lines):
        assert 'PASS updated table, identical version, zero CDB rebuild, DEFAULT veto' in lines
        assert any(s.startswith('UPDATED REGEX ') for s in lines)
    # Cold learn is a single ordinary lookup. Revalidation/publication and
    # installation on the real device are not measured by this bound.
    delta=r['saved_cpu_ms_per_full']['prefix']
    if any(s.startswith('REBUILD ') for s in lines):
        line,=[s.split() for s in lines if s.startswith('REBUILD ')]
        ms=int(line[1])*10
        r['offline_regeneration']=dict(cpu_ms=ms,tasks=int(line[2]),
            elapsed_ms=round(1000*(float(line[4])-float(line[3]))),size=int(line[5]),
            equivalent_hits_if_same_lookup_cost=(int(ms/delta)+1 if delta>0 else None),
            caveat='Scale only. Updated rule has different position and unmeasured cost.')
    return r


if __name__=='__main__':
    print(json.dumps([report(p) for p in sys.argv[1:]],indent=2,sort_keys=True))
