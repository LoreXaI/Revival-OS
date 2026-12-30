# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional regeneration from already sealed archives. No device or network."""
import json
from pathlib import Path
import sys
from credits import DATA, require
from eth06.f25.sim.decoder.poll_decode import capture


def extract(root):
    records = {}
    observed = json.loads((DATA / 't0-85-v1/observed.json').read_bytes())
    for w in observed['windows']:
        if not w.get('bank') or w['status'] != 'complete':
            continue
        base = root/'b/vendor85'/w['alias']
        name = w['alias'] + ('-t0-f25-' if w['index']==7 else '-t0-') + w['case']
        records['85-'+str(w['index'])] = read(base/name/'capture',w['bank']['stream_sha256'])
    for row in json.loads((DATA / 'val-94-v1/validation.json').read_bytes())['cases']:
        base = root / 'a/f6-94/joint/eth06-t0-89-val'
        records['94-'+row['case']] = read(base/('eth06-t0-89-val-t0-'+row['case'])/'capture')
    return records


def read(path, pin=None):
    cap = capture((path/'t0.txt').read_text('ascii'),(path/'poll.bin').read_bytes(),256,False)
    require(cap['stride']==97 and not cap['lost'] and cap['seen']<256*97)
    manifest = json.loads((path/'capture.json').read_bytes())['files']
    require(cap['stream_sha256']==manifest['poll.bin']['sha256']
            and cap['page_sha256']==manifest['t0.txt']['sha256'])
    if pin:
        require(cap['stream_sha256']==pin)
    fields = ['poll_id','budget','tx_desc','rx_desc','refill','reason','queue_lock_calls']
    return dict(columns=fields, rows=[[r[k] for k in fields] for r in cap['polls']],
                pins=[cap['page_sha256'],cap['stream_sha256']], seen=cap['seen'])


if __name__ == '__main__':
    print(json.dumps(extract(Path(sys.argv[1])),sort_keys=True,indent=2))
