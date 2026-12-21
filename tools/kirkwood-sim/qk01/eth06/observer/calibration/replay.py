# SPDX-License-Identifier: GPL-3.0-or-later
"""Read only. From tools/kirkwood-sim run python3 -B path/to/replay.py."""
from collections import Counter
import hashlib
from io import StringIO
import json
from pathlib import Path
from statistics import median
import sys

sys.path.insert(0, str(Path.cwd()))
from adapters.physical import observations, sessions
from adapters.physical.calibrate import BY_FRAME, fit, groups, tsv
from adapters.k5_ethernet import additions
from adapters.k5_ethernet.validate import evaluation
from adapters.sim05 import NFS_NS_BYTE
from core.lab import costs
from qk01.ram.sustain import plan

def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

paths = """profiles/costs.json core/lab.py devices/services.py adapters/physical/calibrate.py
adapters/physical/split.json adapters/physical/sources.json adapters/physical/observations.jsonl
adapters/k5_ethernet/plan.json adapters/k5_ethernet/validate.py adapters/k5_ethernet/validation.tsv
adapters/k5_ethernet/additions.jsonl adapters/k5_ethernet/sources.json adapters/sim05.py
profiles/sim05.py k6/sim06/application.py qk01/shared.py qk01/ram/sensitivity.py
qk01/ram/sustain.py qk01/ram/study.py""".split()
pins = {x:digest(x) for x in paths}
rows = observations()
total = rows + additions()
frozen = fit(rows)  # historical MAC, train only
training = []
for (load,kind,sid), group in groups(rows,'train').items():
    if kind != 'mac':
        continue
    kernel = group[0]['config']['kernel_sha']
    training.append(dict(load=load, series=sid.split('-')[0], kernel=kernel,
        cold=sum(x['context']['cold_start'] for x in group),
        coefficients={k:c for (l,b,k),c in frozen.items() if (l,b)==(load,kernel)}))
external = list(evaluation())
buf = StringIO()
tsv(iter(external),buf)
assert buf.getvalue().encode() == Path('adapters/k5_ethernet/validation.tsv').read_bytes()
irq = [x for x in external if x['metric']=='irq_eth_per_s']
assert sum(x['n'] for x in irq) == 17
monitored = {}
for x in total:
    c=x['context']
    if 'session_irq_samples' in c and not c['session_aborted']:
        sig=x['config']['instrumentation'].split('+')[-1]
        entry=monitored.setdefault(sig,{}).setdefault(x['session'], dict(
            irq_samples=c['session_irq_samples'], dashboard_per_window=[]))
        assert entry['irq_samples']==c['session_irq_samples']
        entry['dashboard_per_window'].append(x['window']['sample_counts']['dashboard'])
software = {x['session']:x['window']['metrics']['thread_median_ns']
            for x in rows if x['session'].startswith('gnutls')}
assert all(costs(p)['software']==software['gnutls-solo'] for p in ('low','mid','high'))
assert costs('zero')['software']==0
root = Path('../../wiki/docs/testing/evidence/qk01/bus-v1')
pins['bus-v1/manifest.json']=digest(root/'manifest.json')
manifest = json.loads((root/'manifest.json').read_bytes())
assert not manifest['profile_update'] and not manifest['fit_allowed']
for path,sha in manifest['attachments'].items():
    assert digest(root/path)==sha
grid=json.loads((root/'sustain.json').read_bytes())
rates={}
for case,raw in zip(plan()['steps'],grid['samples'],strict=True):
    sec=dict(zip(grid['fields'],raw,strict=True))['wall_ns']/1e9
    rates.setdefault(case['operation'],[]).append(case['total_MiB']/sec)
bus=json.loads((root/'sensitivity.json').read_bytes())['bandwidth_MiB_s']
sensitivity={k:dict(wait_delta=v['get_wait_delta_vs_256_ns'],
                    bytes_get=v['get_aggregate']['bytes'], busy_pct=v['get_aggregate']['busy_percent'])
             for k,v in bus.items()}
result=dict(sha256=pins, measured_cpu_ns_per_8MiB=software,
            mixed_minus_solo_pct=(software['gnutls-mixed']/software['gnutls-solo']-1)*100,
            profiles={k:costs(k) for k in ('zero','low','mid','high')},
            synthetic_NFS_ns_per_byte=NFS_NS_BYTE,
            split_phase4=Counter('/'.join(sessions()[x['session']]) for x in rows),
            outcomes=Counter(x['status'] for x in total),
            completed_sessions={k:list(v.values()) for k,v in monitored.items()},
            train_mac=training, conditional_on_frame_rate=BY_FRAME,
            validation_irq=irq, opposite_irq=sum(x['opposite'] for x in irq),
            bus_synthetic=sensitivity, bus_physical=manifest['conditions'],
            sustained_logical_MiB_s={k:median(v) for k,v in rates.items()})
print(json.dumps(result,sort_keys=True,indent=2,allow_nan=False))
