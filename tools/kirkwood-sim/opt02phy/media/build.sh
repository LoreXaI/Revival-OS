#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
set -eu
export TMPDIR="$PWD"
: "${UPNP:?ReadyMedia 1.3.3 directory}" "${CC:?ARM cross compiler}"
(cd "$UPNP" && sha256sum -c - <<'PINS'
18475d6bcd5e60193722a0751395f4d4817658e6e8a2a453c0e4d36812c6bcb7  upnphttp.c
a668d652dba1445fd187d5713e6a684b30f6fca7c584ffd67eea4a110c2d7191  sendfile.h
PINS
)
python3 -B - "$UPNP/upnphttp.c" <<'PY'
from pathlib import Path
import sys
src=Path(sys.argv[1]).read_bytes()
a=src.index(b'static void\nsend_file(')
b=src.index(b'static void\nstart_dlna_header',a)
Path('send_file.inc').write_bytes(src[a:b])
PY
"$CC" -std=gnu11 -Wall -Wextra -Werror -Os -marm -march=armv5te -mfloat-abi=soft -static -s -I"$UPNP" media.c -o media
sha256sum media media.c build.sh send_file.inc
