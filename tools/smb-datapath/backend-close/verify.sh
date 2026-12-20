#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Read-only inputs from the archived C2 tree, r4 TX replay and source files.
set -euo pipefail
export LC_ALL=C
unset REVIVAL_CCM_LAB REVIVAL_CCM_TRACE REVIVAL_SMB_TX REVIVAL_SMB_TX_LOG LD_PRELOAD LD_LIBRARY_PATH
: "${HEADERS:?}" "${CC:?}" "${QEMU:?}" "${C2:?}" "${REPLAY:?}" "${K:?}"
here=$(cd "$(dirname "$0")" && pwd)
(cd "$here" && sha256sum -c SHA256SUMS)
(cd "$K" && sha256sum -c "$here/kernel.sha256")
(cd "$HEADERS" && sha256sum -c "$here/headers.sha256")
python3 -B "$here/../provider-8m/verify.py" "${1:?original cipher.c}" "${2:?generated r4 cipher.c}"
printf '%s  %s\n' 3e733b8bc5cc3609f945da05695e9ab53bab077de7a4d51412e5549756b78c2c "${3:?GnuTLS crypto-api.c}" | sha256sum -c -
grep -Fx '# CONFIG_CRYPTO_AES is not set' "$C2/.config"
grep -Fx 'CONFIG_CRYPTO_LIB_AES=m' "$C2/.config"
lib=$REPLAY/root/usr/lib
private=$lib/revival/samba-cesa
(cd "$lib" && sha256sum -c - <<'HASH'
8e2f9112134c98bcca5d78d51e522307f4848178f5248dc6d4cc0c94f4241446  libcrypto.so.3
HASH
)
readelf -Ws "$lib/samba/libcli-smb-common-private-samba.so" | grep -F 'smb2_signing_encrypt_pdu@@SAMBA_4.22.11_PRIVATE_SAMBA'
readelf -Ws "$lib/samba/libcli-smb-common-private-samba.so" | grep -F 'gnutls_aead_cipher_encryptv2@GNUTLS_3_6_10'
for entry in set_nonce update encrypt digest; do
    readelf -Ws "$lib/libnettle.so.8.10" | grep -F "nettle_ccm_${entry}@@NETTLE_8"
done
tmp=$(mktemp -d)
trap 'for f in arm host; do if test -f "$tmp/$f"; then unlink "$tmp/$f"; fi; done; rmdir "$tmp"' EXIT
flags=(-std=c11 -O2 -Wall -Wextra -Werror "-I$HEADERS" "$here/callback.c")
libs=(-l:libgnutls.so.30 -l:libnettle.so.8)
gcc "${flags[@]}" -fsanitize=address,undefined -fno-sanitize-recover=all "${libs[@]}" -o "$tmp/host"
"$tmp/host" | cmp "$here/host.csv" -
"$CC" "${flags[@]}" "-L$private" "-L$lib" "-Wl,-rpath-link,$lib:$REPLAY/root/lib" "${libs[@]}" -o "$tmp/arm"
run=("$QEMU" -cpu arm926 -L "$REPLAY/root" -E LD_LIBRARY_PATH=/usr/lib/revival/samba-cesa:/usr/lib:/lib)
loaded=$("${run[@]}" -E LD_TRACE_LOADED_OBJECTS=1 "$tmp/arm")
grep -F 'libgnutls.so.30 => /usr/lib/revival/samba-cesa/libgnutls.so.30 ' <<< "$loaded"
grep -F 'libnettle.so.8 => /usr/lib/libnettle.so.8 ' <<< "$loaded"
cmp "$lib/libnettle.so.8" "$lib/libnettle.so.8.10"
"${run[@]}" "$tmp/arm" | cmp "$here/arm.csv" -
echo "OK host + ARM926, RFC 3610 #1 and five whole-message comparisons per architecture"
