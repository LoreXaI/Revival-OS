#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Read local sources only. A new private output directory is required.
set -eu
umask 077
export LC_ALL=C PYTHONDONTWRITEBYTECODE=1
: "${PKG:?}" "${OUT:?}" "${CC_ARM:?}" "${QEMU:?}" "${ARM_ROOT:?}" "${OPENSSL_INCLUDE:?}"
for dir in "$PKG" "$OUT" "$CC_ARM" "$QEMU" "$ARM_ROOT" "$OPENSSL_INCLUDE"; do
    case "$dir" in /*) ;; *) exit 2 ;; esac
done
mkdir "$OUT"
export TMPDIR="$OUT"
cd "$PKG"
sh -n revival-observer-auto
sh -n install-admin.sh
mkdir "$OUT/inc"
ln -s "$OPENSSL_INCLUDE/openssl" "$OUT/inc/openssl"
crypto=$ARM_ROOT/usr/lib/libcrypto.so.3
set -- -std=c11 -O2 -Wall -Wextra -Werror -s -I"$OPENSSL_INCLUDE/arm-linux-gnueabi" -I"$OUT/inc"
"$CC_ARM" "$@" web-watch.c -o "$OUT/web-watch" "$crypto"
"$CC_ARM" "$@" web-watch.c -o "$OUT/agreement" -L"$ARM_ROOT/usr/lib" -l:libcrypto.so.3
cmp "$OUT/web-watch" "$OUT/agreement"
# Compile with the actual installer selector without running its other stages.
python3 -B - "$OUT/selector" <<'PYTEST'
from pathlib import Path
import sys
body=Path('install-admin.sh').read_text()
segment=body[body.index('case "${REVIVAL_WEB_WATCH_EVENTS'):body.index('bins="web-watch ')]
assert 'web-watch.c' in segment
Path(sys.argv[1]).write_text('set -eu\n'+segment)
PYTEST
here="$PKG" build="$OUT/installer" cc="$OUT/compiler"
export here build cc OUT CC_ARM OPENSSL_INCLUDE ARM_ROOT
mkdir "$build"
cat > "$cc" <<'LAUNCH'
#!/bin/sh
exec "$CC_ARM" -I"$OPENSSL_INCLUDE/arm-linux-gnueabi" -I"$OUT/inc" -L"$OUT/inc" "$@"
LAUNCH
chmod 700 "$cc"
ln -s "$crypto" "$OUT/inc/libcrypto.so"
REVIVAL_WEB_WATCH_EVENTS=0 sh "$OUT/selector"
cmp "$build/web-watch" "$OUT/web-watch"
REVIVAL_WEB_WATCH_EVENTS=1 sh "$OUT/selector"
"$CC_ARM" "$@" -DWEB_WATCH_EVENTS web-watch.c -o "$OUT/events" "$crypto"
cmp "$build/web-watch" "$OUT/events"
if REVIVAL_WEB_WATCH_EVENTS=X sh "$OUT/selector"; then exit 1; else [ "$?" = 2 ]; fi
readelf -h "$OUT/web-watch" | grep -Eq 'Machine:[[:space:]]+ARM'
readelf -d "$OUT/web-watch" | grep NEEDED
python3 -B test-web-watch.py --events > "$OUT/host.json"
python3 -B test-web-watch.py --events --cc "$CC_ARM" --qemu "$QEMU" --root "$ARM_ROOT" \
    --cflag=-I"$OPENSSL_INCLUDE/arm-linux-gnueabi" --cflag=-I"$OUT/inc" --crypto "$crypto" > "$OUT/arm.json"
cmp "$OUT/host.json" "$OUT/arm.json"
python3 -B test-web-watch-shell.py > "$OUT/shell.json"
python3 -B test-web-watch-shell.py --busybox "$(command -v busybox)" > "$OUT/busybox.json"
cmp "$OUT/shell.json" "$OUT/busybox.json"
dest=$OUT/overlay/usr/libexec/revival-observer
mkdir -p "$dest"
install -m 0755 "$OUT/web-watch" revival-observer-auto "$dest"
sha256sum install-admin.sh revival-observer-auto web-watch.c watch-fds.h web-watch-events.h test-web-watch-events.c test-web-watch.py test-web-watch-shell.py
cd "$OUT"
sha256sum web-watch events host.json arm.json shell.json busybox.json
