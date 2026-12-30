"""Anonymous summary of local controls. Wall and process clocks in ns."""
import hashlib
import json
from pathlib import Path
import sys
from loop import ORDER, need


def reduce(path):
    raw = Path(path).read_bytes()
    obj = json.loads(raw)
    need(obj['tests']==['pending','short','extra','corrupt'], 'veto')
    need([r['mode'] for r in obj['rows']]==ORDER, 'order')
    obj['log_sha256'] = hashlib.sha256(raw).hexdigest()
    for r in obj['rows']:
        a = sorted(r.pop('gaps_ns'))
        need(len(a)==16*r['mib']-1 and not r['majflt'], 'gaps or faults')
        need(not r['changed_B'] and r['verified']==(r['mode']=='full'), 'contract')
        r['gap_ns'] = {str(q):a[(q*len(a)-1)//100] for q in (50,95,99,100)}
        r['cpu_ms_MiB'] = r['cpu_ns']/1e6/r['mib']
    return obj


if __name__ == '__main__':
    print(json.dumps([reduce(p) for p in sys.argv[1:]], indent=2, sort_keys=True))
