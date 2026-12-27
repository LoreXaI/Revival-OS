# SPDX-License-Identifier: GPL-3.0-or-later
"""Match the old 81d projection and guest 86 outputs from sealed private CSVs."""
from hashlib import sha256
import json
from pathlib import Path
import sys

from .delivery92 import project
from .session92 import summary
from ..sustained import MIB, require
from ..sustained.depth import ZERO
from ..sustained.client_csv import project as previous

ARCHIVE = '321d66f63a2e8416088a1ebdb4a6908f5944e101933cdbf84cc299055795eb78'
PHYSICAL = {
    'qd1':'61021ae084f169293763a156653ff8f4a9f5008b34dc22bf56bb196737c49717',
    'qd2':'932730d32ddd935e6f6babfc9a2eeb2f6e35edb6387a3bb0bdddc05a8d44c549'
}


def pinned(path, pin):
    raw = path.read_bytes()
    require(sha256(raw).hexdigest()==pin, 'historical input')
    return raw


def session(folder, seal, name, cap, window, csv_name='get.csv', tree_name='read-tree.csv'):
    entries = json.loads(pinned(folder/'manifest.json',seal))

    def load(leaf):
        return json.loads(pinned(folder/leaf,entries[leaf]))

    result = load('result.json')
    require(result['phase']=='closed' and result['status']=='pass' and result['session_id']==name
            and all(result[k] is True for k in ('cleanup_verified','cleanup_witness','guards_verified',
                    'listener-cleanup_witness','listener_verified','preflight_verified','postflight_verified',
                    'workspace_released')) and load('standby-verdict.json')['admitted'], 'admission')
    integrity = load('local-integrity.json')
    payload, = integrity['files']
    require(integrity['custody_released'] and integrity['status']=='verified' and payload['match']
            and payload['sha256']==integrity['expected_sha256']==ZERO
            and payload['size']==payload['post_size']==49*MIB, 'integrity')
    return summary(pinned(folder/csv_name,entries[csv_name]), pinned(folder/tree_name,entries[tree_name]),
                   worker=load('worker.json'), endpoints=load('endpoint-pair.json'),
                   negotiation=load('wire.json')['negotiation'], name=name, cap=cap, window=window,
                   digest=payload['sha256'], trace_sha256=entries[csv_name],tree_sha256=entries[tree_name])


def replay(legacy, guest):
    entries = {p:h for h,p in (s.split('  ') for s in pinned(guest/'SHA256SUMS',ARCHIVE).decode().splitlines())}
    history = json.loads(pinned(guest/'guest.json',entries['./guest.json']))
    cases = []
    for i in (0,3,6,9):
        old = history['results'][i]
        path = guest/f'g1-{i}'
        trace,tree = [entries[f'./{path.name}/{leaf}.csv'] for leaf in ('trace','read-tree')]
        raw = pinned(path/'trace.csv', trace)
        args = dict(name=path.name, trace_sha256=trace, digest=old['digest'])
        cap = old['max_read_B']
        row = project(raw,pinned(path/'read-tree.csv',tree),tree_sha256=tree,
                      cap=cap,window=old['client_buffer_B'],**args)
        require(old['rows']==[list(t) for t in zip(row['submit'],row['recv'],row['sink'])]
                and old['duration_ns']==row['duration_ns'], 'guest mismatch')
        if cap==8*MIB:
            require(previous(raw,**args).items() <= row.items(),'legacy guest')
        cases.append({k:row[k] for k in ('id','trace_sha256','tree_sha256','max_read','window_B',
                                        'max_depth','eligible','max_between_sinks_ns','gap_p99_ns')})
    runs = []
    for label, pin in PHYSICAL.items():
        name = 'sys01-eth06-p4-depth-get-81d-'+label
        path = legacy/name
        arm = session(path,pin,name,8*MIB,8*MIB if label=='qd1' else 0)
        raw = (path/'get.csv').read_bytes()
        args = dict(name=name,trace_sha256=arm['trace_sha256'],digest=ZERO)
        row = project(raw,(path/'read-tree.csv').read_bytes(),tree_sha256=arm['tree_sha256'],
                      cap=8*MIB,window=arm['window_B'],**args)
        require(previous(raw,**args).items() <= row.items(),'legacy physical')
        runs.append(arm)
    return dict(guest86=cases, physical81d=runs, manifests=dict(PHYSICAL,guest=ARCHIVE),
                fit_allowed=False, new_measurements=0)


if __name__ == '__main__':
    print(json.dumps(replay(*map(Path,sys.argv[1:])), indent=2, sort_keys=True))
