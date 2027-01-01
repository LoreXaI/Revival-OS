#!/bin/bash
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
export TMPDIR="$N"
export G="$R/out/worktrees/raid1-opt-02/tools/raid1-opt-02/guest"
case "$2" in overlap-ab|overlap-ba) kind=extra;; *) kind=$2;; esac
python3 -B "$here/../guest/prepare.py" "$K" "${RX_KERNEL:-$N/guest}" "$1" "$kind"
python3 -B - "$here" "$1" "$2" <<'PY'
from pathlib import Path
import sys
src,d = map(Path,sys.argv[1:3])
def edit(name,a,b):
    f=d/name
    text=f.read_text()
    if text.count(a)!=1: raise ValueError(a)
    f.write_text(text.replace(a,b))
edit('guest.py',str(src.parent/'control.c'),str(src/'control.c'))
# Reconstitute OPT-01 launcher input from the byte-identical OPT-02 control.
edit('guest.py','p=b.inputs(lab,work)',"""initial = HERE/'baseline'
k = initial/'build/linux-6.12.119/arch/arm/boot'
k.mkdir(parents=True)
(k/'zImage').write_bytes((lab/'lab-results/raid1-opt-02/c/kit/native').read_bytes())
p=b.inputs(lab,initial)""")
if sys.argv[3].startswith("overlap"):
    prev=src.parent/'rx2'
    edit('services.sh',(src.parent/'guest/extra.in').read_text(),(prev/'overlap.in').read_text())
    edit('probe.c',(src.parent/'guest/extra.inc').read_text(),(prev/'overlap.inc').read_text())
    edit('probe.c','if(argc==3 && !strcmp(argv[1],"extra")) return extra(argv[2]);',
         'if(argc==2 && !strcmp(argv[1],"pressure")) return overlap(1);')
    edit('probe.c','#include <fcntl.h>','#define _GNU_SOURCE\n#include <fcntl.h>')
    edit('probe.c','NROUND=24','NROUND=48')
    edit('probe.c','init>32768','init>184320')
    edit('probe.c','(size_t)(init-20480)*1024','(size_t)169*M')
    if sys.argv[3]=="overlap-ba":
        edit("services.sh","for spec in 0 23; do","for spec in 23 0; do")
PY
cd "$1"
python3 -B guest.py run:d16:up:write >log 2>&1 || { tail -n 16 log; tail -n 16 run/console; exit 1; }
