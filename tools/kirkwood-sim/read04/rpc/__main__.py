# SPDX-License-Identifier: GPL-3.0-or-later
import argparse
import json
from pathlib import Path
from .capture import guest, physical, independent
from .analysis import analyse

p = argparse.ArgumentParser()
p.add_argument('folder',type=Path)
p.add_argument('--extract',type=Path,metavar='LAB')
args = p.parse_args()
folder = args.folder
if args.extract:
    folder.mkdir(exist_ok=False)
    for k,x in [('series',independent(args.extract)),('physical',physical(args.extract)),('guest',guest(args.extract/'raid1-read-04/nfs-c'))]:
        (folder/(k+'.json')).write_text(json.dumps(x,indent=2,sort_keys=True)+'\n')
print(json.dumps(analyse(*(json.loads((folder/(s+'.json')).read_bytes())
                        for s in ('physical','guest','series'))),indent=2,sort_keys=True))
