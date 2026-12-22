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
cd "$(dirname "$0")"/../../..
setup=mem02/samba/setup
python3 -B -m mem02.samba.setup.prepare "$1"
lib=$REPLAY/root/usr/lib
(cd "$HEADERS" && sha256sum -c "$1/headers.sha256")
(cd "$lib" && echo '1daa3b8a7dc50a3f2ccb391d99de44c898f4b5eef7b65a4f7a20579868e180f8  libnettle.so.8' | sha256sum -c -)
flags=(-std=gnu11 -O2 -Wall -Wextra -Werror -fPIE -pie -fstack-protector-strong -D_FORTIFY_SOURCE=2
       -I"$HEADERS" -I"$1" -I"$setup" -pthread -Wl,-z,now,-z,relro,-z,noexecstack)
gcc "${flags[@]}" -DHOST_ONLY "$1/setup.c" -l:libnettle.so.8 -o "$1/setup.host"
"$CC" "${flags[@]}" "$1/setup.c" "-L$lib" "-Wl,-rpath-link,$lib:$REPLAY/root/lib" -l:libnettle.so.8 -o "$1/setup.arm"
readelf -d "$1/setup.arm" | grep NEEDED
"$QEMU" -cpu arm926 -L "$REPLAY/root" -E LD_LIBRARY_PATH=/usr/lib:/lib \
  -E LD_TRACE_LOADED_OBJECTS=1 "$1/setup.arm" | grep -F 'libnettle.so.8 => /usr/lib/libnettle.so.8 '
python3 -B -m mem02.samba.setup.check "$1/setup.host" > "$1/host.jsonl"
(cd "$1" && sha256sum setup.arm setup.host original.c tx.c fixture.h observe.h setup.c host.jsonl > SHA256SUMS)
sha256sum "$setup"/{prepare.py,meter.h,build.sh,check.py}
