#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
set -euo pipefail
cd "$(dirname "$0")"
: "${O:?fresh absolute directory}" "${CC:?ARM compiler}" "${HEADERS:?includes}" "${REPLAY:?r4 TX replay}"
export LC_ALL=C
unset LD_LIBRARY_PATH LD_PRELOAD REVIVAL_CCM_LAB REVIVAL_CCM_TRACE REVIVAL_SMB_TX REVIVAL_SMB_TX_LOG ABI_FIXTURE
[[ $O = /* && $REPLAY = /* ]]
mkdir -m 700 "$O"
lab="$PWD/../../../../docs/evidence/v1.91-rc1/tools/smb-datapath/tx-buffers"
native=${NATIVE:-"$PWD/../../backend-close/native"}
root="$REPLAY/root"
lib="$root/usr/lib"
(cd "$lab" && sha256sum -c SHA256SUMS)
(cd "$native" && sha256sum -c - <<'HASH'
c594bc24a931a33c26bd4242a852dd05b05bcae8e734700d442c0d6bfb898c65  tx.c
cdfdbf173305a8d16099c200999c63e52fdcc8ba8bcc426df6d05ac3064b0dfb  tx.h
7adc373fef54f39744231cf307d2d49a420c558ef6e96a1bc5f0bad951b2746d  extract.py
HASH
)
(cd "$HEADERS" && sha256sum -c "$native/../headers.sha256" && sha256sum -c - <<'HASH'
e5f50e687f42d1176aa685818981d632780098df79e3a26f927b3f72efdc22f0  nettle/memxor.h
8ebe43c9fda756ced830e07cce163250dea96b8bfc5e75b7407189e5e3a31625  nettle/cbc.h
HASH
)
cp "$REPLAY/smb2_signing.h" "$O/"
# This verifies the actual r4 header, Samba, GnuTLS and Nettle object digests.
ROOTFS="$root" bash "$lab/build.sh"
python3 -B "$native/extract.py" "$O"
python3 -B prepare.py "$lab" "$O"
flags=(-std=gnu11 -O2 -Wall -Wextra -Werror -fstack-protector-strong -D_FORTIFY_SOURCE=2
       -I"$O" -I"$HEADERS" -I"$native" -I"$lab" -Wl,-z,now,-z,relro)
libs=(-L"$lib/revival/samba-cesa" -L"$lib" -L"$lib/samba"
      -Wl,-rpath-link,"$lib:$lib/samba:$root/lib" -l:libgnutls.so.30 -l:libnettle.so.8 -ldl)
build_dso(){
    local mode=$1 object=$2
    shift 2
    "$CC" "${flags[@]}" "$@" -fPIC -fvisibility=hidden -fstack-usage -c "$object" -o "$O/$mode.o"
    "$CC" "${flags[@]}" "$@" -fPIC -fstack-usage -c hook.c -o "$O/hook-$mode.o"
    "$CC" "${flags[@]}" -shared -Wl,-z,defs "$O/hook-$mode.o" "$O/$mode.o" "${libs[@]}" -o "$O/tx-$mode.arm.so"
}
build_dso native "$native/tx.c"
build_dso fixture fixture.c -DOFFLINE_CHECKS
for kib in 32 120; do
    for ext in '' -diag; do
        variant=()
        if [[ -z $ext ]]; then variant+=(-DCLEAN_MEASURE); fi
        "$CC" "${flags[@]}" "-DTX_MODE=\"native$kib\"" "${variant[@]}" "$O/launcher.c" -o "$O/serve-native-$kib$ext"
    done
done
for test in ../shapes.c abort.c; do
    "$CC" "${flags[@]}" "$test" -l:libcli-smb-common-private-samba.so "${libs[@]}" -o "$O/$(basename "$test" .c).arm"
done
(cd "$O" && sha256sum tx-native.arm.so serve-native-* > listener.sha256 && cat listener.sha256)
