"""Re-check original V3 guest receipts, returning only synthetic aggregates."""
from pathlib import Path
import re, json, hashlib, sys


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(obj):
    if not obj:
        raise ValueError('incomplete guest')


def receipt(directory):
    start = json.loads((directory/'start.json').read_text())
    mode = start['mode']
    check(start['boot']['kernel']=='db3efcd93f32ef85451dc847063d382654fa87fb12d2613f7c8a4f1030b76ea5')
    check(start['case']==['raid1',2,'1.0'])
    pins = {k:digest(directory/k) for k in ['console','start.json']}
    check(json.loads((directory/'end.json').read_text()) == pins)
    log = (directory/'console').read_text()
    check('FINISH rc=0' in log and 'RR-RETURN' in log and
          'System halted instead' in log and 'VERIFIED LDMIA-U '+mode in log)
    check(not re.search('BUG:|WARNING: CPU:|Kernel panic|Oops:|Call trace:',log))
    hashes = re.findall(r'([a-f0-9]{64})  /tmp/got', log)
    transition = mode=='transition'
    check(len(set(hashes))==1 and len(hashes)==(5 if transition else 2))
    if transition:
        check('DEGRADED-OK' in log and 'RECOVER-READ' in log and
              'I/O error, dev' not in log and 'Pass 5:' in log)
    else:
        side,peer,lba = {'fault0':('sdb','sdc',32768),'fault1':('sdc','sdb',130816)}[mode]
        check('REDIRECT-OK' in log and f'I/O error, dev {side}, sector {2048+lba} ' in log
              and f'{side}3: rescheduling sector {lba}' in log
              and f'redirecting sector {lba} to other mirror: {peer}3' in log)
    return dict(mode=mode,end=digest(directory/'end.json'),pins=pins,
                shell=start['kit']['fault.sh'],reads_4096=len(hashes),block_sha256=hashes[0],
                bad_dsa='bad DSA' in log,abort='ABORT operation complete' in log)


results = [receipt(Path(p)) for p in sys.argv[1:]]
check([r['mode'] for r in results]==['fault0','fault1','transition'])
print(json.dumps(results,indent=2,sort_keys=True))
