#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Check exported aggregates. Raw inputs are only needed to repeat extraction."""
from pathlib import Path
import json, subprocess, sys
p=Path(__file__).resolve().parent
def read(name):
    return json.loads((p/name).read_bytes())
if not __debug__: raise RuntimeError("Run without -O")
def replay(arm,name):
    text=subprocess.check_output([sys.executable,"-B",p/"compare.py",
        p/"stock.json",p/(arm+".json"),p/"stock-pins.json",p/(arm+"-pins.json")])
    assert text==(p/name).read_bytes()
    return json.loads(text)
a=replay("first","first-impact.json")
b=replay("final","comparison.json")
assert a.pop("test")=="35116f88f5df0eaaf59f0e765430af4a2ab4609586bc1d7a24a5a023d124fef8"
assert b.pop("test")=="56e0b907ef78abe43fe423ff81bdde8f52282ba5fd9435b199b4d094ca255675"
assert a==b
observed=read("link.json")
src=read("stock.json")
assert observed["fit_allowed"] is False
assert observed["sha256"]=="088f4c6ff2ba68e17a1ff1bc87db866c53afc26f973c0c581323394466c41639"
assert [r['t'] for r in observed["observed"]]==[3335,3368,3401]
for r in observed['observed']:
    for i,physical in enumerate(r["roles"]):
        guest=src['scenarios']['match'][str(r['t'])]['roles'][i]
        assert len(physical)==9
        assert all((guest["probes"]-3 if k=="probes_since_start" else guest[k])==v
                   for k,v in physical.items())
first=read("first.json")
final=read("final.json")
assert first.pop('source_sha256') and final.pop('source_sha256') and first==final
for x in [src,final]:
    for k,series in x['scenarios'].items():
        expected={3335,3368,3434,{'age75':3410,'age76':3411}.get(k,3401)}
        expected.update({3270} if k in ('age75','age76','young','youngio') else {130,165})
        assert set(map(int,series))==expected
        for role in (0,1):
            smart=0
            for probes,t in enumerate(sorted(expected),1):
                obs=series[str(t)]['roles'][role]
                smart += int(obs['smart'])
                assert obs['acquired']==obs['attempts']==smart and obs['probes']==probes
                if obs['power']!='spinning':
                    assert obs['attr'] is None and obs['temperature'] is None and not obs['smart']
                else:
                    assert obs['temperature']==31
                    assert (obs['attr']==t)==obs['smart']
print('PASS: 3 x 56 publications, two roles each, 3 archived anchors')
