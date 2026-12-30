"""Reduce only private synthetic guest receipts. Run offline."""
import hashlib
import json
import os
from pathlib import Path
import sys

sys.path.insert(0,os.environ['G'])
import launch as l

root=Path(sys.argv[1])
def pin(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def receipt(folder,group,idx=0):
    path=root/folder/f'{group}-{idx:02}'
    case=l.CASES[idx if group=='compat' else 1]
    if case[0]=='raid1':
        source=root/('plain' if folder=='unwatched' else 'pick')
        mod,note=source/'raid1.ko',source/'note'
        if folder=='ref':
            source=root.parents[1]/'raid1-opt-02/c/kit'
            mod,note=source/'U.ko',source/'U.note'
        l.prev.PINS.update({'LDMIA-U.ko':pin(mod),'LDMIA-U.note':pin(note)})
    boot,result=l.prev.receipt(path,group,'LDMIA-U',case)
    lines=(path/'console').read_text().splitlines()
    result.update(kernel=boot['kernel'],end=pin(path/'end.json'),
                  bad_dsa=any('bad DSA' in s for s in lines),
                  abort=any('ABORT operation complete' in s for s in lines))
    if case[0]=='raid1':
        result.update(module=pin(mod))
        if folder!='ref':
            l.check('SELECT-ARMED' in lines and 'SELECT-OFF' in lines,'toggle')
        if folder in ('compat','confirm'):
            counter,=[int(s.split()[1]) for s in lines if s.startswith('COUNTER ')]
            result.update(decisions=counter)
            l.check((counter>0)==(case[1]==2),'scope')
    if group=='functional':
        l.check('TAIL-PASS 8 8' in lines,'tail')
    return result


result={'compat':[receipt('compat','compat',i) for i in range(12)],
        'active':[receipt('compat',k) for k in ('functional','writer')],
        'fault':[receipt('ref','fault0'),receipt('confirm','fault0'),
                 receipt('unwatched','fault0'),receipt('unwatched','fault1')]}
bad=root/'compat/fault0-00'
l.check(not (bad/'end.json').exists() and
        pin(bad/'start.json')==result['fault'][1]['pins']['start.json'] and
        'FAULT-BEGIN' in (bad/'console').read_text() and
        'TIMEOUT' in (root/'compat.log').read_text(),'exclusion')
result['excluded']={'reason':'fault0 observer timeout after FAULT-BEGIN',
                    'pins':{k:pin(bad/k) for k in ('start.json','console')}}
result['h3']={f.name:pin(f) for f in (root/'h3').glob('*.ko')}
print(json.dumps(result,indent=2,sort_keys=True))
