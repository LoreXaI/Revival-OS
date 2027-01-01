"""Summarise the three isolated guest boots. No controller or privileged path."""
from hashlib import sha256
import json
from pathlib import Path
import sys

def digest(p):
    return sha256(p.read_bytes()).hexdigest()

def one(root, suite):
    con = root/'run/console'
    lines = [s.strip() for s in con.read_text(errors='replace').splitlines() if s.strip()]
    start = json.loads((root/'run/start.json').read_text())
    assert start['boot']['root_md'] == '67d1d758be6438b27b4cd1c7557769adea70c3e721fdeed8bbe7e27ac8203bfa'
    assert all(v in lines for v in ['IDENTITY LDMIA-U','RA-RESTORED 128','PASS-READ03',
                                    'VERIFIED LDMIA-U services raid1 2 1.0','FINISH rc=0'])
    assert not any('FAIL line' in l for l in lines)
    doses = []
    for i, line in enumerate(lines):
        if not line.startswith('BEGIN '):
            continue
        chunk = lines[i+1:lines.index('END '+line[6:],i)]
        assert chunk.count('PASS-CONTENT')==1
        stats = [[int(v) for v in l.split()] for l in chunk
                 if len(l.split())==17 and all(v.isdigit() for v in l.split())]
        assert len(stats)==4
        item = {'case':line[6:],'resident_pages':[l for l in chunk if l.startswith(('TAIL ','PEAK '))],
                'reads':[stats[j+2][0]-stats[j][0] for j in (0,1)],
                'sectors512':[stats[j+2][2]-stats[j][2] for j in (0,1)]}
        doses.append(item)
    assert len(doses)=={'ref':6,'trial':8,'stress':3,'severe':1}[suite]
    if suite in ('ref','trial'):
        assert any('rsize=262144' in l and ' /tmp/nfs-read ' in l for l in lines)
    return {'console_sha256':digest(con), 'start_sha256':digest(root/'run/start.json'),
            'probe_c_sha256':digest(root/'probe.c'),'boot':start['boot'],'doses':doses,
            'pressure':[l for l in lines if l.startswith(('pgscan_','oom_kill '))]}

if __name__=='__main__':
    if not __debug__ or len(sys.argv)!=5:
        raise SystemExit('expected reference, trial, stress, severe directories')
    result={suite:one(Path(root),suite) for suite,root in zip(('ref','trial','stress','severe'),sys.argv[1:])}
    assert result['trial']['boot']==result['stress']['boot']==result['severe']['boot']
    print(json.dumps(result,indent=2,sort_keys=True))
