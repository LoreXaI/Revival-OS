# SPDX-License-Identifier: GPL-3.0-or-later
"""Anonymous cumulative readings. Optionally compare sealed offline frames."""
import json
from pathlib import Path
import sys
from .replay import source,REF,DIR,INPUTS
from .services import PIN
from read04.first import require,sha

VM = ('pgsteal_file','workingset_refault_file','pgscan_file','pgsteal_direct')
DEV = ('md0','rd0','rd1')
EDGES = [
    [5161231,3996,5163571,434853,29250724,21589850,7661936],
    [5167251,10647,5169591,434901,29303932,21643058,7661936],
    [5181697,25358,5184078,434901,29421620,21702690,7719992],
]
PLAN = dict(privileged='6d151751339ba8327adace64e90aa61cfde08a6344383bcc79f268f84756ec64',
            http_long='ec0de66ff8016de7ca06285faa774455aae1b623492d63e4b240a6b506c16461')


def extract(path,digest):
    raw = path.read_bytes()
    require(sha(raw)==digest,'frame digest')
    lines = [line.split() for line in raw.splitlines() if line.startswith((b'VM ',b'BLOCK '))]
    counters = {r[1].decode():int(r[2 if r[0]==b'VM' else 4]) for r in lines}
    return [counters[k] for k in VM+DEV]


def suite(root=None):
    raw = source(REF,DIR+'grow512-191/'+INPUTS['multi'])
    require(sha(raw)==PIN,'data')
    rows = [r for r in json.loads(raw) if r['test'].startswith('bdi-')]
    require([r['bdi_kib'] for r in rows]==[128,256,256,128],'order')
    if root:
        for name,digest in PLAN.items():
            require(sha((root/(name+'.py')).read_bytes())==digest,'plan digest')
    edges = []
    for i,r in enumerate(rows):
        before,after = EDGES[min(i,2)],EDGES[min(i+1,2)]
        if root:
            for j,(tag,values) in enumerate((('before',before),('after',after))):
                path = root/r['test']/('nas-'+tag+'.stdout')
                require(extract(path,r['raw'][j])==values,'private edge')
        members = r['members']
        delta = [r['vm'][k] for k in VM]+[members[k][2] for k in DEV]
        require([y-x for x,y in zip(before,after)]==delta,'public delta')
        require(all(members[k][2]%8==0 for k in DEV),'page multiple')
        require(delta[4]==delta[5]+delta[6]==8*delta[1],'aggregate only')
        edges.append(dict(test=r['test'],uptime_s=r['uptime'],raw_sha256=r['raw'],
                          before=before,after=after))
    missing = rows[1]['vm']['workingset_refault_file']
    upper = rows[0]['vm']['pgsteal_file']
    lower = max(0,missing-rows[1]['vm']['pgsteal_file'])
    require(0<=lower<=upper<=missing,'conditional interval')
    return dict(columns=list(VM)+[k+'_read_sectors' for k in DEV],
                source=REF,data_sha256=PIN,private_scripts_sha256=PLAN,frames=edges,
                closed_model_only=dict(bdi2_initial_missing_pages=[lower,upper],
                                       bdi2_recycled_at_least_pages=missing-upper))


if __name__=='__main__':
    print(json.dumps(suite(Path(sys.argv[1]) if len(sys.argv)>1 else None),indent=1,sort_keys=True))
