"""Public offline replay. Extract only synthetic guest counters from private logs."""
import argparse
import hashlib
import json
from pathlib import Path
import re

DOSE = 16 * 1024**2 + 37
RUNS = {
    'base1': [0, 0],
    'pair1': [0, 20, 21, 22, 23, 24, 24, 23, 22, 21, 20, 0],
    'mixed1': [22, 23, 24],
    'short1': [0, 20, 23, 23, 20, 0],
    'guard1': [20, 25, 25, 20],
    'fault1': [25], 'fault2': [25],
}
ERRORS = ['error/private/v2', 'error/private/v3']
NEGATIVE = ['error/private/v1', 'ext1', 'ext2']
FIELDS = ('eligible', 'moved', 'cache', 'error', 'noslot')


def check(ok, *message):
    if not ok:
        raise ValueError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def extract(root):
    data = {}
    for key in [*RUNS, *ERRORS, *NEGATIVE]:
        path = root/key/'run'
        if key in NEGATIVE and not path.exists():
            continue
        pins = {f.name: sha(f) for f in path.iterdir()
                if f.name in {'start.json', 'end.json', 'console'}}
        obj = data[key] = dict(pins=pins)
        if key in NEGATIVE:
            continue
        end = json.loads((path/'end.json').read_bytes())
        check(all(pins[k] == end[k] for k in ('console', 'start.json')), key)
        start = json.loads((path/'start.json').read_bytes())
        check(start['case'] == ['raid1', 2, '1.0'] and start['tag'] == 'LDMIA-U', key)
        obj['boot'] = start['boot']
        obj['kit'] = {k:v for k,v in start['kit'].items()
                      if k.endswith('.ko') or k in ('probe','services.sh','guest.sh')}
        check(sha(path.parent/'services.sh') == obj['kit']['services.sh'], key)
        lines = (path/'console').read_text().splitlines()
        check('VERIFIED LDMIA-U services raid1 2 1.0' in lines and
              'FINISH rc=0' in lines and 'PASS run' in (path.parent/'log').read_text(), key)
        check(not re.search(r'BUG:|WARNING:|Oops:|Kernel panic', '\n'.join(lines)), key)
        if key in ('guard1','fault1','fault2'):
            check('BLOCK4096 OK' in lines and 'EXT4-REMOUNTED' in lines and
                  any(' root ext4 ' in x or '/root ext4 ' in x for x in lines), key)
        # No service configuration, hostnames, file handles or payloads.
        allow = ('ARM PART TICKS WRITE_NS PROBE STATS WRITE: COMMIT: DONE RXTEST '
                 'CASE OP SNAP BYTES WRPC NFSD GATE EXT4-REMOUNTED MODULES-READY').split()
        obj['records'] = [' '.join(x.split()) for x in lines if x.split() and x.split()[0] in allow]
    pins = {}
    for line in (root/'h3-final.log').read_text().splitlines():
        if re.fullmatch(r'[0-9a-f]{64}  [\w./-]+', line):
            h, name = line.split()
            pins[name] = h
    check(len(pins)==7, pins)
    return dict(boots=data, h3=pins, guest_config=sha(root/'module.config'))


def arm(key, records):
    result = []
    prev = [0]*5
    phases = ['first'] if key=='fault2' else ['first','rewrite']
    check(records.count('MODULES-READY') == 1, key)
    for line in records:
        tag, *x = line.split()
        if tag == 'ARM':
            mode = int(x[0])*10+int(x[1])
            check(x[2]=='256', key)
            row = {'mode': mode}
            parts = []
        elif tag == 'PART':
            phase = x[0]
            parts.append(phase)
            ticks = []
            stage = row[phase] = {}
        elif tag == 'TICKS':
            vals = list(map(int,x[1:]))
            ticks.append(sum(vals[n] for n in (0,1,2,5,6,7)))
        elif tag == 'WRITE_NS':
            check(len(ticks)==2 and ticks[1]>=ticks[0], key)
            stage['ms'] = int(x[0])/1e6
            stage['busy_ticks'] = ticks[1]-ticks[0]
            stage['global_ms_MiB'] = round((ticks[1]-ticks[0])*10*2**20/DOSE, 3)
        elif tag == 'STATS':
            now = list(map(int,x))
            diff = [u-v for u,v in zip(now,prev)]
            check(len(now)==5 and min(diff)>=0, key)
            stage.update(zip(FIELDS,diff))
            prev = now
        elif tag in ('WRITE:', 'COMMIT:'):
            want = len(phases)*(65 if tag=='WRITE:' else 1)
            check(list(map(int,x[:3]))==[want,want,0] and x[-1]=='0', key,line)
            if tag=='WRITE:':
                over = int(x[3])-len(phases)*(DOSE+3)
                check(over%want==0, key)
                row['mean_overhead_B'] = over//want
            else:
                row['commits'] = want
        elif tag == 'DONE':
            check(parts==phases and mode==int(x[0]) and row['commits']==len(phases)
                  and row['mean_overhead_B'] in (116,128,132), key)
            for part in phases:
                st = row[part]
                check(st['ms']>0 and (key=='base1' or 'moved' in st), key)
                moved = st.get('moved',0)
                check(0<=moved<=4096 and (part=='first' or not moved), key)
                check(not st.get('noslot') and st.get('error',0)==int(
                    key.startswith('fault') and part=='first'), key)
                if mode==25 and part=='first':
                    check(moved>0, key)
                if mode in (21,22,23,24) and part=='first':
                    expected = 4096 if key!='mixed1' else (0 if mode==24 else 4032)
                    check(moved==expected,key)
                st['ordinary_copy_B'] = DOSE-4096*moved
            result.append(row)
    check([r['mode'] for r in result] == RUNS[key], key)
    ext = key in ('guard1','fault1','fault2')
    check(records.count('EXT4-REMOUNTED')==int(ext), key)
    check(records.count(f'PROBE send {DOSE} OK')==len(result)*len(phases) and
          records.count(f'PROBE verify {DOSE} OK')==len(result)*(2*len(phases)+1)+int(ext), key)
    check([x for x in records if x.startswith('RXTEST')]==(
        ['RXTEST zero=1 restored=1 private=1','RXTEST retry=1'] if key.startswith('fault') else []),key)
    return result


def error_run(lines):
    out = {}
    for line in lines:
        tag,*x = line.split()
        if tag=='CASE':
            k=x[0]
            current=out[k]={'nfsd_write_B':[]}
            seen = set()
        elif tag=='OP':
            check(x[-2:]==['0','0'],line)
            seen.add(x[0])
            if x[0] in ('fail','fs'):
                check(x[1:3]==['-1','28'],line)
            if x[0]=='odd':
                check(x[1:]==['65539','0','-2','0','0','0','0','0'],line)
        elif tag=='SNAP':
            nr,size,blocks,b0,b1,bad=map(int,x[1:])
            if x[0]=='P':
                inode=nr
                check((size,b0,bad)==(131072,57,0),line)
            if x[0] in ('M','L'):
                check(size==0,line)
            if x[0] in ('W','Z','S'):
                check((size,b0,b1,bad)==(65540,0,113,0),line)
                check((nr==inode)==(k!='EN'), line)
            current[x[0]]=size
        elif tag=='NFSD':
            current['nfsd_write_B'].append(int(x[1]))
        elif tag=='DONE':
            check(('ok' if k=='SL' else 'fs' if k=='EF' else 'fail') in seen
                  and 'odd' in seen and ('reset' in seen)==(k in ('ER','ET')), k)
            check(x==[k] and {'P','W','Z','S'}<=current.keys(),line)
    check(set(out)==set('EL SL EF EU EA ER ET EN EL2'.split()) and
          lines.count('GATE OK')==9 and lines.count('OP odd 65539 0 -2 0 0 0 0 0')==9, 'cases')
    return out


def replay(data):
    runs = data['boots']
    rows = {k:arm(k,runs[k]['records']) for k in RUNS}
    effects = {}
    for key,a,b in [('pair1',0,20),('pair1',20,21),('pair1',20,22),('pair1',20,23),
                    ('pair1',20,24),('short1',20,23),('guard1',20,25)]:
        left,right = [[r for r in rows[key] if r['mode']==v] for v in (a,b)]
        check(len(left)==len(right)==2,key)
        effects[f'{key}_{a}_to_{b}']={part:[
            round(100*(y[part]['ms']/x[part]['ms']-1),3) for x,y in zip(left,right)]
            for part in ('first','rewrite')}
    return dict(rows=rows,wall_percent=effects,
                enospc={k:error_run(runs[k]['records']) for k in ERRORS})


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('source',type=Path)
    cli.add_argument('--extract',action='store_true')
    args=cli.parse_args()
    res=extract(args.source) if args.extract else replay(json.loads(args.source.read_bytes()))
    print(json.dumps(res,indent=2,sort_keys=True))
