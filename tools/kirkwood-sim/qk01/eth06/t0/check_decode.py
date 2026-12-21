from pathlib import Path
from decode_h3 import capture, causes, cause_index

lines=Path('mock.txt').read_text().splitlines()
assert lines.pop()=='2688 trials, 30762 callbacks'
a,b,c=('\n'.join(part)+'\n' for part in (lines[:1408],lines[1408:-11],lines[-11:]))
zero,peer,missed=map(capture,[a,b,c])
assert zero['lost']==1 and zero['saved']==256
assert peer['bank']==1 and peer['saved']==10 and not peer['lost']
assert missed['polls'][-1]['complete_done'] is False
assert missed['polls'][-1]['rearm_ns'] and missed['polls'][-1]['queue_lock_calls']==3
assert not missed['fit_allowed']
assert missed['causes']['irq']['by_class']['tx']==1 and missed['causes']['napi']['by_class']['tx']==1
assert missed['totals']['ie_normal']==1 and missed['totals']['reclaim_empty']==1
for i in range(17):
    m=(0x80000 if i&1 else 0)|(4 if i&4 else 0)|(2 if i&10 or i==16 else 0)
    d=(1 if i&2 else 0)|(0x10000 if i&8 else 0)|(0x8000 if i==16 else 0)
    assert cause_index(dict(main_masked=m,ext_raw=d))==i
    flags=causes([int(j==i) for j in range(17)])
    assert sum(flags['by_class'].values())==(0 if i==16 else i.bit_count())
    assert flags['multiple']==(i.bit_count()>1)
bad=[a[:-1],a+'x\n',b.replace(' 0 4 1\n',' 0 5 1\n'),a.replace('256 1 0','256 0 0'),
     c.replace('poll 2','poll 3'),c.replace('poll 2 1 0 1 1','poll 2 1 0 1 0'),
     c.replace('dma 0','dma 7'),c.replace('fill 0','fill 1'),
     c.rsplit(' ',1)[0]+' 0\n',c.replace('write','budget'),c.replace('v4','v3'),
     c.replace('irq 0','irq 1'),c.replace('napi 1','napi 2'),
     c.replace('napi 1 0 1','napi 1 1 0'),c.replace('napi 1 0 1','napi 1 1 1'),
     c.replace('ie 0','ie 1'),c.replace('ie 0 0 0 1','ie 0 0 0 2'),
     c.replace('irq 0','irq 4294967296'),a.replace('napi 0','napi 1',1)]
assert all(x not in (a,b,c) for x in bad)
for corrupt in bad:
    try: capture(corrupt)
    except ValueError: continue
    raise AssertionError(corrupt[:128])
print('decoder PASS 3 banks, 17 cause indices,',len(bad),'malformed or inconsistent captures rejected')
