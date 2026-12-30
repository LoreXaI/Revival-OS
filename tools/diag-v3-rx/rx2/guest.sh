#!/bin/bash
set -euo pipefail
umask 077
export G="$R/out/worktrees/raid1-opt-02/tools/raid1-opt-02/guest"
export TMPDIR="$N"
here=$(cd "$(dirname "$0")" && pwd)
kind=$2
if [[ "$2" = overlap* ]]; then kind=extra; fi
python3 -B "$here/../guest/prepare.py" "$K" "${RX_KERNEL:-$N/guest}" "$1" "$kind"
python3 -B - "$here" "$1" "$2" <<'PY'
from pathlib import Path
import sys
src,d = map(Path,sys.argv[1:3])
def edit(name,a,b):
    f=d/name
    text=f.read_text()
    assert text.count(a)==1, a
    f.write_text(text.replace(a,b))
edit('guest.py',str(src.parent/'control.c'),str(src/'control.c'))
if sys.argv[3].startswith("overlap"):
    edit('services.sh',(src.parent/'guest/extra.in').read_text(),(src/'overlap.in').read_text())
    edit('probe.c',(src.parent/'guest/extra.inc').read_text(),(src/'overlap.inc').read_text())
    edit('probe.c','if(argc==3 && !strcmp(argv[1],"extra")) return extra(argv[2]);',
         'if(argc==2 && !strcmp(argv[1],"pressure")) return overlap(1);')
    edit('probe.c','#include <fcntl.h>','#define _GNU_SOURCE\n#include <fcntl.h>')
    if sys.argv[3] in ("overlap-ab","overlap-ba"):
        edit("probe.c","NROUND=24","NROUND=48")
        edit("probe.c","init>32768","init>184320")
        edit("probe.c","(size_t)(init-20480)*1024","(size_t)169*M")
        if sys.argv[3]=="overlap-ba":
            edit("services.sh","for spec in 0 23; do","for spec in 23 0; do")
PY
cd "$1"
python3 -B guest.py run:d16:up:write >log 2>&1 || { tail -14 log; tail -15 run/console; exit 1; }
