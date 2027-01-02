#!/bin/bash
# Overlay for the installed UID-191 p1. Preserve its kernel and all account tools.
set -euo pipefail
umask 077
: "${CC:?}" "${KIT:?}"
[[ $# == 2 && $CC == /* && $KIT == /* ]]
src=$(realpath -e "$1")
out=$(realpath -m "$2")
base=b87a22aaac4ffdcdbd29cf46bebe85b801e5c11dcce345d8e762ce94fc319df3
echo "$base  $src" | sha256sum --quiet -c -
tmp=$(mktemp -d)
trap 'python3 -c "import shutil,sys; shutil.rmtree(sys.argv[1])" "$tmp"' EXIT
cd "$(dirname "$0")/../.."
fs=buildroot/full-system
web=buildroot/package/revival-lan-observer
stage=$tmp/smb-global-191
debugfs -R "dump /usr/lib/libcrypto.so.3 $tmp/libcrypto.so" "$src"
test -s "$tmp/libcrypto.so"
C_INCLUDE_PATH="$KIT/inputs/arm-linux-gnueabi" "$CC" -std=c11 -O2 -Wall -Wextra -Werror \
    -I"$web" -I"$KIT/inputs/include" "$fs/config/revivalctl.c" \
    "$KIT/inputs/lib/libjansson.a" -L"$tmp" -lcrypto -o "$tmp/revivalctl"
readelf -h "$tmp/revivalctl" | grep -Eq 'Machine:[[:space:]]+ARM'
sh "$web/render-index.sh" 1 1 "$tmp/public"
install -Dm755 "$tmp/revivalctl" "$stage/usr/sbin/revivalctl"
install -Dm755 "$fs/revival-smb-read-only" "$stage/usr/sbin/revival-smb-read-only"
install -Dm755 "$fs/config/adapters/samba" "$stage/usr/libexec/revival/config/adapters/samba"
install -Dm644 "$fs/config/domains/samba.json" "$stage/usr/libexec/revival/config/domains/samba.json"
install -Dm644 "$fs/config/data-policy.sh" "$stage/usr/lib/revival/config-data-policy.sh"
install -Dm644 "$tmp/public/view-settings.js" "$stage/usr/share/revival-observer/public/view-settings.js"
PYTHONPATH=tools/smart-final-01 python3 -B - "$src" "$stage" "$out" "$base" <<'PY'
import json
from pathlib import Path
import sys
from layer import compose_image, debug, require
src, stage, out = map(Path, sys.argv[1:4])
compose_image(src, stage, out, sys.argv[4], dict(version="1.91-rc2", return_version="1.91-rc2"))
record = json.loads((out / 'p1.json').read_text())
expected = {'/' + str(p.relative_to(stage)) for p in stage.rglob('*') if p.is_file()}
require(len(expected) == 6 and set(record['delta']) == expected, 'SMB update scope')
require(debug(out / 'candidate.ext4', 'cat /etc/revival/release') == b'1.91-rc2\n', 'release')
PY
