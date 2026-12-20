#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
set -euo pipefail
export LC_ALL=C
unset LD_LIBRARY_PATH LD_PRELOAD LD_AUDIT
umask 077
: "${HEADERS:?}" "${CC:?}" "${QEMU:?}" "${REPLAY:?}"
[[ $# == 1 && $1 = /* ]]
mkdir "$1"
export TMPDIR="$1"
cd "$(dirname "$0")"
python3 -B prepare.py "$1"
lib=$REPLAY/root/usr/lib
(cd "$HEADERS" && sha256sum -c "$1/headers.sha256")
(cd "$lib" && echo '1daa3b8a7dc50a3f2ccb391d99de44c898f4b5eef7b65a4f7a20579868e180f8  libnettle.so.8' | sha256sum -c -)
flags=(-std=gnu11 -O2 -Wall -Wextra -Werror -fPIE -pie -fstack-protector-strong -D_FORTIFY_SOURCE=2
       -I"$HEADERS" -I"$1" -pthread -Wl,-z,now,-z,relro,-z,noexecstack)
gcc "${flags[@]}" -DHOST_ONLY probe.c -l:libnettle.so.8 -o "$1/net.host"
"$CC" "${flags[@]}" probe.c "-L$lib" "-Wl,-rpath-link,$lib:$REPLAY/root/lib" -l:libnettle.so.8 -o "$1/net.arm"
readelf -d "$1/net.arm" | grep NEEDED
"$QEMU" -cpu arm926 -L "$REPLAY/root" -E LD_LIBRARY_PATH=/usr/lib:/lib \
  -E LD_TRACE_LOADED_OBJECTS=1 "$1/net.arm" | grep -F 'libnettle.so.8 => /usr/lib/libnettle.so.8 '
python3 -B check.py "$1/net.host" > "$1/host.jsonl"
(cd "$1" && sha256sum net.arm original.c tx.c fixture.h observe.h)
sha256sum probe.c check.py prepare.py build.sh
