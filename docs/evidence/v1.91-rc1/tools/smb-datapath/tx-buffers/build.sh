#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
set -euo pipefail
cd "$(dirname "$0")"
: "${O:?absolute output directory}" "${ROOTFS:?extracted r4 root}" "${CC:?arm compiler}" "${HEADERS:?include tree}"
mkdir -p "$O"
printf '%s  %s\n' e767f4fa213ed0409e46434920bb78ee34bb66baebd921145a2f8c25aed8ccca "$O/smb2_signing.h" | sha256sum -c -
sed -n '/^struct smb2_signing_key {$/,/^};$/p' "$O/smb2_signing.h" > "$O/signing-key.inc"
lib="$ROOTFS/usr/lib"
(cd "$lib" && sha256sum -c - <<'HASHES'
0b0b5db34845c59d5842d41d644572bedae8e763a594e7512b360d47bce50bd7  samba/libcli-smb-common-private-samba.so
fd14504c3d48974f21ec6f07a1c6c0a121f76fed7fff70b58a15863112cee8e4  samba/libsmbd-base-private-samba.so
6da01d2a6bac1c2646c1d00fa6007a8ea883f51b7c3cd4ddab22b42ce6b449e4  revival/samba-cesa/libgnutls.so.30
1daa3b8a7dc50a3f2ccb391d99de44c898f4b5eef7b65a4f7a20579868e180f8  libnettle.so.8
HASHES
)
flags=(-std=gnu11 -O2 -Wall -Wextra -Werror -fstack-protector-strong -D_FORTIFY_SOURCE=2
       -I"$O" -I"$HEADERS" -Wl,-z,now,-z,relro)
libs=(-L"$lib/revival/samba-cesa" -L"$lib" -L"$lib/samba"
      -Wl,-rpath-link,"$lib:$lib/samba:$ROOTFS/lib" -l:libgnutls.so.30 -lnettle -ldl)
"$CC" "${flags[@]}" -fPIC -shared -Wl,-z,defs tx.c "${libs[@]}" -o "$O/tx-buffers.arm.so"
"$CC" "${flags[@]}" -fPIC -shared ../aead-timing.c -ldl -o "$O/aead-timing.arm.so"
test_flags=(-fno-builtin-memmove -fno-builtin-memcpy check-samba.c -l:libcli-smb-common-private-samba.so)
"$CC" "${flags[@]}" "${test_flags[@]}" "${libs[@]}" -o "$O/check-samba.arm"
"$CC" "${flags[@]}" -rdynamic -DFAULT_TEST -Wl,--no-as-needed "${test_flags[@]}" "${libs[@]}" -o "$O/check-errors.arm"
sha256sum "$O/tx-buffers.arm.so"
