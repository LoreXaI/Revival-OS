# SPDX-License-Identifier: GPL-3.0-or-later
"""Validate mincore checks, actor data, marker progression and BIO shape."""
from collections import Counter
import json
from pathlib import Path
import re
import sys
from .reduce import dose, digest, require


def report(base, build):
    folder = base/'run'
    trial = folder/'trial'
    start = json.loads((trial/'start.json').read_text())
    for fn, pin in json.loads((trial/'end.json').read_text()).items():
        require(digest(trial/fn)==pin, fn)
    require(start['boot']['kernel']==json.loads((build/'build.json').read_text())['native']
            and start['kit']['raid1.ko']=='6ec4adcdeb62b21182223669dc932e86866b778ee35932636e97f1283a3676b6',
            'ref identity')
    raw = (trial/'console').read_bytes().decode().replace('\r','')
    require(not re.search(r'BUG:|WARNING: CPU:|Kernel panic|Oops:|Call [Tt]race:|FAILED',raw), 'warning')
    for token in ['PASS-CACHE','VERIFIED LDMIA-U services raid1 2 1.0','FINISH rc=0','System halted instead']:
        require(token in raw,token)
    rows = []
    for stride, start_at in ((0,0),(32,4096),(128,4096),(32,4352),(128,4352)):
        for request in (128,256):
            key = f'{stride} {start_at} {request}'
            body = raw.split(f'BEGIN {key}\n')[1].split(f'END {key}\n')[0]
            hot = (5120-start_at)//2 if stride else 0
            require(f'RESIDENT {stride} {start_at} {hot} 5120' in body, 'residency')
            stat = dose(body,'drain',request,0)
            bios = [(int(p),int(n)) for p,n in re.findall(r'PLX \d+ bio (\d+) (\d+) ',body)]
            # Count whole BIOs starting in the window separately from touched pages.
            indices = [p for idx,n in bios for p in range(idx,min(idx+n,4864))]
            cold = {p for p in range(3968,4864)
                    if not stride or p<start_at or ((p-start_at)//stride)%2}
            require(len(indices)==len(cold) and set(indices)==cold, 'cold page coverage')
            rows.append(dict(start_mib=start_at//256,stride_kib=stride*4,request_kib=request,
                             resident_pages=hot,markers=stat['markers'],req_pages=stat['req_pages'],
                             grant_pages=[int(p) for p in re.findall(r'PLX \d+ grow (\d+) ',body)],
                             bio_kib=Counter(n*4 for p,n in bios),cold_pages_in_window=len(cold)))
    return dict(kernel=start['boot']['kernel'],raid1=start['kit']['raid1.ko'],rows=rows,
                inputs={str(f.relative_to(folder)):digest(f) for f in (folder/'guest.py',folder/'probe.c',
                        folder/'services.sh',trial/'console',trial/'start.json',trial/'end.json')})


if __name__ == '__main__':
    print(json.dumps(report(Path(sys.argv[1]),Path(sys.argv[2])),indent=2,sort_keys=True))
