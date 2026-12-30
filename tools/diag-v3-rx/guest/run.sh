#!/bin/bash
set -eu
umask 077
export G="$R/out/worktrees/raid1-opt-02/tools/raid1-opt-02/guest"
export TMPDIR="$J"
here=$(cd "$(dirname "$0")" && pwd)
python3 -B "$here/prepare.py" "$K" "${RX_KERNEL:-$J/guest}" "$1" "$2"
cd "$1"
python3 -B guest.py run:d16:up:write >log 2>&1 || { tail -18 log; exit 1; }
