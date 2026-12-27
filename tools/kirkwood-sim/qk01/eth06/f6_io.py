# SPDX-License-Identifier: GPL-3.0-or-later
"""QK core-v1 paired storage sensitivity, identical GET observation points."""
import gzip
import json
import sys
from hashlib import sha256

from .f5_84.freeze import pack
from .f6_service import ROOT
from .sustained import require
from audit import contention as audit
import shared

FOLDER = ROOT.parent/'qk01'
PINS = {
    'net-v1/geometry.json.gz':audit.GEOMETRY,
    'core-v1/members.json.gz':'3eda9786a4b5d54cb33987d22290ba2ceb6a5927e7793d938d3a5c94fabd684f',
    'core-v1/results.json':'a31d714fa8766d91102cfea37a93bbd4861de3286355458cb5de58037c38eca9',
}


def load(name):
    raw = (FOLDER/name).read_bytes()
    require(sha256(raw).hexdigest()==PINS[name],'reference')
    return json.loads(gzip.decompress(raw) if name.endswith('.gz') else raw)


def projection(original, base, alignment):
    # Same placement as audit.contention.verify, paired at identical timestamps.
    events = [dict(zip(audit.FIELDS,r,strict=True),clock='host',status='ok')
              for r in base['events']]
    frames, jobs = [], []
    for j in base['jobs']:
        window = original[j['source_begin']:j['source_end']]
        placement = audit.core_inputs._place(window,j,alignment,frames)
        jobs.append(dict(j,placement=placement))
    return dict(base,frames=frames,jobs=jobs,events=events,alignment=alignment)


def compare():
    base = load('core-v1/members.json.gz')
    previous = load('core-v1/results.json')['alignments']
    require(base['input_sha256']==audit.PACKET and not base['fit_allowed'],'historical cohort')
    original = [dict(t_us=t,direction=d,length=n,service=s)
                for t,d,n,s in load('net-v1/geometry.json.gz')]
    results = []
    for alignment in audit.ALIGNMENTS:
        p = projection(original,base,alignment)
        for provider in ('software','cesa'):
            full,_,busy = shared.simulate(p,provider,256)
            prior = previous[alignment]['scenarios'][provider]
            require(full['get_probes']['p95_ns']==prior['get_p95_ns']
                    and full['total']['cpu_busy_ns']==prior['cpu_busy_ns']
                    and full['memory']['wait_ns']==prior['memory_wait_ns'],'historical replay')
            empty,_,quiet = shared.simulate(dict(p,events=[]),provider,256)
            require(full['nic']['drops']==empty['nic']['drops']==0 and
                    full['storage']['completed']==len(p['events']) and
                    empty['storage']['completed']==0,'storage control')
            results.append(dict(alignment=alignment,provider=provider,with_io=shared.stats(busy.values()),
                                no_io=shared.stats(quiet.values()),paired_ns=shared.paired(quiet,busy)))
    return dict(schema='eth06-apps-io-v1',fit_allowed=False,source_kind='scenario',
                inputs=PINS,frames=len(p['frames']),member_ops=len(p['events']),results=results,
                limits=['QK-01 RAID1 open loop, same emissions and scheduler probes in GET intervals.',
                        'Suppress member events only. Not a tmpfs execution or throughput prediction.',
                        'Horizon after GETs differs. No comparison of whole-run CPU fractions.'])


if __name__ == '__main__':
    target = ROOT/'paths-88-v1/storage.json'
    result = pack(compare())
    if sys.argv[1:]==['--create']:
        with target.open('xb') as f:
            f.write(result)
    else:
        require(len(sys.argv)==1 and target.read_bytes()==result,'storage replay')
    print(sha256(result).hexdigest())
