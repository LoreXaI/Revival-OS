#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# From qk01, after building the unmodified net experiment.
set -euo pipefail
export LC_ALL=C
unset LD_LIBRARY_PATH LD_PRELOAD LD_AUDIT
umask 077
: "${HEADERS:?}" "${CC:?}" "${QEMU:?}" "${REPLAY:?}"
[[ $# == 1 && $1 = /* ]]
mkdir "$1"
python3 -B mem02/samba/net/prepare.py "$1"
python3 -B -m mem02.samba.net.dst24 "$1"
lib=$REPLAY/root/usr/lib
flags=(-std=gnu11 -O2 -Wall -Wextra -Werror -fPIE -pie -fstack-protector-strong -D_FORTIFY_SOURCE=2
       -I"$HEADERS" -I"$1" -pthread -Wl,-z,now,-z,relro,-z,noexecstack "$1/dst24.c"
       "-L$lib" "-Wl,-rpath-link,$lib:$REPLAY/root/lib" -l:libnettle.so.8)
"$CC" "${flags[@]}" -DCHECK_HEAP_ONLY -o "$1/heap.arm"
for arm in stock direct; do
    "$QEMU" -cpu arm926 -L "$REPLAY/root" "$1/heap.arm" "$arm" full 56
done
"$CC" "${flags[@]}" -o "$1/net.arm"
sha256sum "$1"/{plan.json,net.arm} mem02/samba/net/dst24.py
