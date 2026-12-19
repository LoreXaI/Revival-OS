#!/usr/bin/env bash
# Standalone offline checks. The output directory must be new.
set -euo pipefail
export LC_ALL=C
unset REVIVAL_CCM_LAB REVIVAL_CCM_TRACE
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../../../../../.." && pwd)
out=${1:?pass a fresh output directory}
mkdir -m 700 "$out"
flags=(-std=c11 -O2 -Wall -Wextra -Werror)
sanitize=(-fsanitize=address,undefined -fno-sanitize-recover=all)
if [[ -n ${HEADER_DIR:-} ]]; then flags+=("-I$HEADER_DIR"); fi
libs=(-l:libgnutls.so.30 -l:libnettle.so.8)
gcc "${flags[@]}" "${sanitize[@]}" \
    "$here/ccm-api.c" "${libs[@]}" -o "$out/ccm-api.host"
"$out/ccm-api.host" | tee "$out/host.json"

check() {
    local actual
    actual=$(sha256sum "$2" | cut -d' ' -f1)
    [[ $actual == "$1" ]] || { echo "unexpected digest for ${2##*/}" >&2; exit 1; }
}
if [[ -n ${UPSTREAM_CIPHER:-} ]]; then
    python3 "$repo/cesa/smb-ccm-transform-lab/prepare.py" "$UPSTREAM_CIPHER" "$out/cipher.c" \
        --hardware-only --guard-contention --optimized-ccm
    check 94c712926e56fb6327ff4b25bae0eeb37a94cd67f7b8b8bdf0fcb15f0282252c "$out/cipher.c"
    sed -n '/^enum { BLOCK/,/^static int seal(/{ /^static int seal(/!p; }' \
        "$out/cipher.c" > "$out/tx-helpers.inc"
    gcc "${flags[@]}" "${sanitize[@]}" "-I$out" "$here/send-lengths.c" \
        "${libs[@]}" -o "$out/lengths.host"
    "$out/lengths.host" | tee "$out/lengths.csv"
fi

if [[ -n ${R4_ROOT:-} ]]; then
    : "${ARM_CC:?set ARM_CC}" "${QEMU_ARM:?set QEMU_ARM}" "${HEADER_DIR:?set HEADER_DIR}"
    check 65c00ffdad2cb00efa58563571c1eae24d9935d3dbcceafa3640c78368f345fc "$R4_ROOT"
    lib=$out/root/lib
    mkdir -p "$lib"
    dump() {
        debugfs -R "dump $1 $2" "$R4_ROOT"
        test -s "$2"
    }
    dump /usr/libexec/revival/samba-cesa/smbd "$out/smbd"
    check c1782d08c9a0ff5915cc8f9949c0b96e775d324c6c03f0eb0354ff45001bf564 "$out/smbd"
    readelf -d "$out/smbd" | grep -F 'Shared library: [/usr/lib/revival/samba-cesa/libgnutls.so.30]'
    for profile in lab net; do
        dump "/lib/modules/6.12.119-lcd-$profile-revival-direct-services/modules.dep" \
             "$out/$profile.dep"
        grep -E '/(af_alg|algif_skcipher|marvell-cesa)\.ko:' "$out/$profile.dep"
        if grep -Eq '/(algif_aead|ccm)\.ko:' "$out/$profile.dep"; then exit 1; fi
    done
    dump /lib/ld-linux.so.3 "$lib/ld-linux.so.3"
    dump /lib/libc.so.6 "$lib/libc.so.6"
    dump /lib/libgcc_s.so.1 "$lib/libgcc_s.so.1"
    dump /lib/libatomic.so.1.2.0 "$lib/libatomic.so.1"
    dump /usr/lib/revival/samba-cesa/libgnutls.so.30 "$lib/libgnutls.so.30"
    dump /usr/lib/libnettle.so.8.10 "$lib/libnettle.so.8"
    dump /usr/lib/libhogweed.so.6.10 "$lib/libhogweed.so.6"
    dump /usr/lib/libgmp.so.10.5.0 "$lib/libgmp.so.10"
    dump /usr/lib/libz.so.1.4 "$lib/libz.so.1"
    dump /usr/lib/libunistring.so.5.2.0 "$lib/libunistring.so.5"
    dump /usr/lib/libtasn1.so.6.6.5 "$lib/libtasn1.so.6"
    check 6da01d2a6bac1c2646c1d00fa6007a8ea883f51b7c3cd4ddab22b42ce6b449e4 "$lib/libgnutls.so.30"
    check 1daa3b8a7dc50a3f2ccb391d99de44c898f4b5eef7b65a4f7a20579868e180f8 "$lib/libnettle.so.8"
    "$ARM_CC" "${flags[@]}" "$here/ccm-api.c" "-L$lib" "-Wl,-rpath-link,$lib" \
        "${libs[@]}" -o "$out/ccm-api.arm"
    "$QEMU_ARM" -cpu arm926 -L "$out/root" "$out/ccm-api.arm" | tee "$out/arm.json"
    if [[ -n ${UPSTREAM_CIPHER:-} ]]; then
        "$ARM_CC" "${flags[@]}" "-I$out" "$here/send-lengths.c" "-L$lib" \
            "-Wl,-rpath-link,$lib" "${libs[@]}" -o "$out/lengths.arm"
        "$QEMU_ARM" -cpu arm926 -L "$out/root" "$out/lengths.arm" | cmp "$out/lengths.csv" -
    fi
fi
(cd "$out" && shopt -s nullglob && sha256sum ccm-api.* lengths.* *.json > SHA256SUMS)
