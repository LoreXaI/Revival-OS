# SPDX-License-Identifier: GPL-3.0-or-later
"""Reduce both 1.91 suites and retain exact credit runs in server page coordinates."""
import json
from pathlib import Path
import re
import sys
from .episodes import episode,event,sha
from .native_results import boot,require
from .threshold_guest import ADDED

MODES = ('G512','M16','M8','M4','M2','M1')
CASES = ('long 128','long 256','shed 128')
BASE = Path(__file__).resolve().parents[3]/'wiki/docs/testing/evidence/grow-final-02/v1'


def capture(folder,label,new):
    report = {}
    raw = (folder/'scope'/label/'use/trial/console').read_bytes().decode().replace('\r','')
    doses = dict(re.findall(r'^GF (.+?)\n(.*?)^DONE \1$',raw,re.S|re.M))
    for k in CASES:
        d = new['rows'][k]
        seq = [event(x) for x in re.findall(r'^EV (.*)$',doses[k],re.M)]
        credit = 4096 if label in ('E256','G512') else 256*int(label[1:])
        x = episode(seq,label!='G512',d['gap_ns'],credit)
        require([v.index for v in seq if v.kind=='G']==d['grants'],'position')
        lost = x['before']['lost_increments']+x['after']['lost_increments']
        runs = x['grants']
        require(all(r['last']>=r['first'] for r in runs),'run')
        report[k] = dict(runs=runs,lost_steps=lost,guards=x['guards'],workers=x['workers'],
                         credits=x['increments'])
    return report


def reduce(old,n,x):
    data = dict(sources={},observed={},added={})
    archive = {}
    for kind in ('brief','use'):
        p = BASE/(kind+'.json')
        data['sources'][kind] = sha(p)
        archive[kind] = json.loads(p.read_bytes())['modes']
    for m in MODES:
        label = 'E256' if m=='M16' else m
        folder = x if label in ADDED else n
        rec = {k:boot(old,folder,label,k=='use') for k in archive}
        if label in ADDED:
            data['added'][m] = rec
        else:
            require(all(rec[k]==a[label] for k,a in archive.items()),'archival parity '+m)
        data['observed'][m] = capture(folder,label,rec['use'])
    return data


def complete(data):
    allrows = dict(data['added'])
    for k,h in data['sources'].items():
        p = BASE/(k+'.json')
        require(sha(p)==h,k)
        for label,r in json.loads(p.read_bytes())['modes'].items():
            if label in ('E256','G512','M1'):
                allrows.setdefault('M16' if label=='E256' else label,{})[k]=r
    return allrows


if __name__=='__main__':
    print(json.dumps(reduce(*map(Path,sys.argv[1:])),sort_keys=True,separators=(',',':')))
