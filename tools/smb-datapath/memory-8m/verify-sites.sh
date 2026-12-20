#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
set -euo pipefail
cd "$(dirname "$0")"
: "${QEMU:?qemu-arm executable}" "${O:?absolute verified tx-buffers replay directory}"
: "${HEADERS:?development headers}" "${CC:?ARM GCC}"
unset REVIVAL_CCM_LAB REVIVAL_CCM_TRACE REVIVAL_SMB_TX REVIVAL_SMB_TX_LOG REVIVAL_SMB_AEAD_TIMINGS
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
umask 077
root="$O/root"
tx=../../../docs/evidence/v1.91-rc1/tools/smb-datapath/tx-buffers
lib="$root/usr/lib"
gnutls=/usr/lib/revival/samba-cesa/libgnutls.so.30
sha256sum -c - <<HASH
3353df8ecd0cf2121963fc5cdda72675953f364151f3ec998362e86f1d84fb1b  $tx/check-samba.c
6da01d2a6bac1c2646c1d00fa6007a8ea883f51b7c3cd4ddab22b42ce6b449e4  $root$gnutls
e30f3a0e7476f722a283f638ecdbf8d40d1e822db6651d0bc8e1e10f30522a25  $root/lib/libc.so.6
0b0b5db34845c59d5842d41d644572bedae8e763a594e7512b360d47bce50bd7  $lib/samba/libcli-smb-common-private-samba.so
HASH
# Keep the original synthetic Samba assertions. Remove its own interception,
# which would hide the three allocator calls and override the memcpy observer.
python3 -B - "$tx/check-samba.c" "$tmp/check.c" <<'PY'
from pathlib import Path
import sys
src = Path(sys.argv[1]).read_text()
src = src[:src.index("/* The following observer")] + "#include <errno.h>\n" + src[src.index("static void put32"):]
src = src[:src.index("    if (len == 8388608)")] + "    errno = EINTR;\n" + src[src.index("    NTSTATUS status ="):]
src = src[:src.index("    if (watch)")] + '    printf("status=%u errno=%d\\n", status.v, errno);\n' + src[src.index("    assert(k.cipher_hnd &&"):]
src = src.replace("    check(8388608, 5, 0);", """    check(122880, 5, 0);
    check(122880, 6, 0);
    check(65536, 7, 0);""")
Path(sys.argv[2]).write_text(src)
PY
flags=(-std=gnu11 -O2 -Wall -Wextra -Werror -fstack-protector-strong -Wl,-z,now,-z,relro)
"$CC" "${flags[@]}" -fPIC -shared -fno-builtin-memcpy -Wl,-z,defs sites.c -ldl -o "$tmp/sites.so"
"$CC" "${flags[@]}" -I"$tx" -I"$O" -I"$HEADERS" "$tmp/check.c" -L"$lib/samba" \
      -L"$lib/revival/samba-cesa" -L"$lib" -Wl,-rpath-link,"$lib:$lib/samba:$root/lib" \
      -l:libcli-smb-common-private-samba.so -l:libgnutls.so.30 -lnettle -ldl -o "$tmp/check.arm"
arm=("$QEMU" -cpu arm926 -L "$root" -E LD_LIBRARY_PATH=/usr/lib/revival/samba-cesa:/usr/lib:/usr/lib/samba:/lib)
"${arm[@]}" -E LD_PRELOAD="$gnutls" "$tmp/check.arm" > "$tmp/reference"
: > "$tmp/sites.csv"
probe=("${arm[@]}" -E LD_PRELOAD="$tmp/sites.so:$gnutls" -E REVIVAL_SMB_AEAD_TIMINGS="$tmp/sites.csv")
"${probe[@]}" -E LD_TRACE_LOADED_OBJECTS=1 "$tmp/check.arm" > "$tmp/loader"
test "$(grep -c libgnutls.so "$tmp/loader")" = 1
grep -Fq "$gnutls" "$tmp/loader"
if grep -q 'not found' "$tmp/loader"; then exit 1; fi
"${probe[@]}" "$tmp/check.arm" > "$tmp/observed"
cmp "$tmp/reference" "$tmp/observed"
python3 -B - "$tmp/sites.csv" <<'PY'
from pathlib import Path
import sys
from sites import parse_site
rows = parse_site(Path(sys.argv[1]).read_bytes(), 3)
assert [r['message_bytes'] for r in rows] == [122960, 122960, 65616]
print("ARM926 r4 Samba: same return and errno, reference, RX, rejection, 42/42 site events")
PY
test ! -e b1-sites.arm.so && test ! -L b1-sites.arm.so || exit 1
install -m 600 "$tmp/sites.so" b1-sites.arm.so
sha256sum b1-sites.arm.so
