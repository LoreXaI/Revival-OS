#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Input is the private reconstruction made by the s1lab fixture.
set -euo pipefail
umask 077
export LC_ALL=C
unset LD_LIBRARY_PATH LD_PRELOAD LD_AUDIT
where=$(cd "$(dirname "$0")" && pwd)
: "${HEADERS:?}"
mkdir "$2"
out=$(cd "$2" && pwd)
cd "$1"
export TMPDIR="$out"
git -C "$where" show 8caabe228351774008f58f93c66f67821f08e9f4:tools/smb-s1/headers.sha256 > "$out/headers.sha256"
(cd "$HEADERS" && sha256sum --quiet -c "$out/headers.sha256")
gcc -std=gnu11 -O2 -Wall -Wextra -Werror -fstack-protector-strong -D_FORTIFY_SOURCE=2 \
    -I"$HEADERS" -Ibuildroot/full-system/samba-s1 -Itools/smb-s1 -pthread -Wl,-z,now,-z,relro \
    "$where/f6_cost.c" -l:libnettle.so.8 -o "$out/clock"
sha256sum buildroot/full-system/samba-s1/tx.{c,h} tools/smb-s1/test.c > "$out/inputs.sha256"
cd "$out"
timeout 180 taskset -c "${F6_CPU:?}" ./clock > elapsed.csv
sha256sum clock elapsed.csv inputs.sha256 > SHA256SUMS
