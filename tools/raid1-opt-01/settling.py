#!/usr/bin/env python3
"""Read the excluded mixed96-01 exposure. Never infer a check rate from idle edges."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from custody import verify, idle
from mixed import need

PIN = "10e57214ca73b4857538dc79537b7baef4cd6e7741989542f008e342c699b922"
PLAN = "f2b6d2bfe0ee41b5b305ab2f65b485cbaf7821d2dd1073d86c45b81bd99e7563"
ORDER = ["ARMED", "GO", "ACK", "GUARD", "CANCEL", "RELEASE", "FINAL"]


def collect(root):
    count = verify(root, PIN)
    state = json.loads((root/'result.json').read_bytes())
    gate = json.loads((root/'gate.json').read_bytes())
    need(gate['a_freeze_sha256']==PLAN and gate['id']=='raid1-opt-01-mixed96-01', 'plan')
    ctrl = json.loads((root/'controller.json').read_bytes())
    raw = (root/'events').read_bytes()
    pc = (root/'events.pc').read_bytes().splitlines(keepends=True)
    need(raw == b''.join(s.split(b' ',1)[1] for s in pc), 'events')
    need(not (root/(root.name+'-smb')).exists(), 'unexpected application')
    need(ctrl['measurement'] is None and not ctrl['valid'] and ctrl['stop_reasons']==['GUARD']
         and ctrl['status']==0 and ctrl['final']=='cancelled_verified', 'state')
    hooks = (root/'hooks.log').read_text().splitlines()
    need(hooks.count('post idle') == 2 and hooks.count('settling settling')==1, 'hooks')
    samples = idle(root,'before') + idle(root,'after')
    edges = []
    for row in samples:
        need(row['boot_sha256']==gate['plan']['identity'], 'same boot')
        edges.append(dict(uptime_s=[row['uptime'],row['uptime_end']], storage_irq=row['irq']['storage'],
            array_stat=row['array_stat'], members=[x['stat'] for x in row['members']],
            temperature_C=[x['temperature_c'] for x in row['members']]))
    return dict(manifest_sha256=PIN, files=count, state=state, plan_sha256=PLAN, edges=edges,
                event_log=raw.decode('ascii'),hooks=hooks)


def reduce(data):
    state = data['state']
    need(data['manifest_sha256']==PIN and data['plan_sha256']==PLAN and
         state['state']=='released' and state['remote_cleanup_verified']
         and state['native_release_verified'] and not state['timing_eligible'], 'return')
    rows = [r.split() for r in data['event_log'].splitlines()]
    need([r[0] for r in rows]==ORDER and rows[-1][2:]==['cancelled_verified'], 'custody')
    t = {name:int(at) for name,at,*_ in rows}
    need(list(t.values())==sorted(t.values()), 'clock')
    prior,a,b,after = data['edges']
    need(a['uptime_s'][1] < t['ARMED']/1000 < t['FINAL']/1000 < b['uptime_s'][0], 'bounds')
    need(all(row['array_stat'][:8]==a['array_stat'][:8] for row in data['edges']), 'array')
    delta = [[v-u for u,v in zip(x,y,strict=True)] for x,y in zip(a['members'],b['members'],strict=True)]
    return dict(go_ack_ms=t['ACK']-t['GO'],ack_guard_ms=t['GUARD']-t['ACK'],
                cancel_release_ms=t['RELEASE']-t['CANCEL'],storage_irq=b['storage_irq']-a['storage_irq'],
                members=[dict(read_ops=x[0],read_sectors=x[2],write_sectors=x[6]) for x in delta],
                timing_eligible=False)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('source',type=Path)
    p = cli.parse_args().source
    data = collect(p) if p.is_dir() else json.loads(p.read_bytes())['data']
    print(json.dumps(dict(data=data,result=reduce(data)),indent=2,sort_keys=True))
