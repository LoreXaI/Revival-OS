# SPDX-License-Identifier: GPL-3.0-or-later
"""Extract only the public counters from the custodian's sealed offline trials."""
from hashlib import sha256
import json
from pathlib import Path
import sys

from .boot import IMAGES, require

SEAL = '6ba90e518e6d471c52ab34fb8128a6b78b57138bd464c0004cd9bb53c5bccce3'


def extract(folder):
    folder = Path(folder)
    manifest = (folder/'SHA256SUMS').read_bytes()
    require(sha256(manifest).hexdigest() == SEAL, 'unexpected offline manifest')
    pins = {k:v for v, k in (s.split('  ',1) for s in manifest.decode().splitlines())}

    def data(name):
        p = folder/name
        require(p.is_file() and not p.is_symlink(), 'receipt')
        raw = p.read_bytes()
        require(sha256(raw).hexdigest() == pins[name], 'receipt mismatch')
        return raw

    def receipt(name):
        return json.loads(data(name+'.json'))

    u = receipt('sameusb85')
    require(all(v is True for k,v in u.items() if k not in ('bytes','scope','live_authorization'))
            and u['live_authorization'] is False, 'simulated medium')
    p = receipt('pairs')['pairs']
    swu = receipt('signed-usb')['routes']
    for direction, name, opposite in (('forward','P4-T0','return'), ('return','T0-P4','forward')):
        files = p[direction]['files']
        require((files['revival-direct.uImage'],files['RootFS1-stock.bin']) == IMAGES[direction]
                and swu[name]['verified_by_ordinary_signer'] is True
                and swu[name]['target_p1_sha256'] == p[direction]['p1_sha256']
                and swu[name]['source_p1_sha256'] == p[opposite]['p1_sha256'], 'pair binding')
    require(data('rescue/verdict.log').count(b'PASS ') == 2, 'ARM926 rescue')
    q = receipt('qts-mock85')
    require(all(t['veto'] for t in q['negative_replays'].values()), 'negative control')
    cases = receipt('qts-selector85')['results']
    require({(c['direction'], c['case']) for c in cases if c['passed']} ==
            {(d,n) for d in ('forward','return')
             for n in ('complete','stale NOR','bad final readback')}, 'selector')
    responses = receipt('endpoint85')['tests']
    require([r['outcome'] for r in responses] == ['complete','interrupted','interrupted']
            and all(r['child_reap']=='2/2' for r in responses), 'loopback')
    return dict(schema='eth06-kit-offline-85-v1', manifest_sha256=SEAL,
                p1_round_trip='ARM926-rescue', signed_routes=sorted(swu),
                p1_sha256={k:v['p1_sha256'] for k,v in p.items()},
                simulated_usb=u, qts_mock=dict(selector_cases=len(cases),
                negative_cases=len(q['negative_replays']),
                historical_h3_pairs=q['matched_historical_H3_readback_pairs'],
                simulated_round_trips=q['probe_round_trips_emulated']),
                loopback=responses, physical=False, fit_allowed=False)


if __name__ == '__main__':
    print(json.dumps(extract(sys.argv[1]), indent=2, sort_keys=True))
