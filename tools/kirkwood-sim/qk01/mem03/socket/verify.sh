#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# One pinned revision, four disposable copies. No networking or live service.
set -euo pipefail
umask 077
export LC_ALL=C
unset LD_LIBRARY_PATH LD_PRELOAD LD_AUDIT
here=$(cd "$(dirname "$0")" && pwd)
repo=$(realpath -e "$1")
out=$(realpath -m "$2")
mkdir "$out"
export TMPDIR="$out"
: "${HEADERS:?absolute ARM headers}"
base=8caabe228351774008f58f93c66f67821f08e9f4
direct=$here/../../mem02/samba/direct/s1-direct.patch
check() {
    printf '%s  %s\n' "$1" "$2" | sha256sum --quiet -c -
}
check 73dd5a9cf31c0d6c424c78b7290d97841a9c60fd37d0c0507e9eaadf042e0259 "$direct"
check 84a0f94da5638421fe6310b156fe3fb28eb08ce83014579a657d92e2052173a8 "$here/socket.patch"
check ab0914b649bef2b82caff81ded4a15aa2b7351f320bb18d60ee4cfad66779553 "$here/both.patch"
for variant in stock direct socket both; do
    root="$out/$variant"
    mkdir "$root"
    git -C "$repo" archive "$base" buildroot/full-system tools/smb-s1 | tar -xf - -C "$root"
    cd "$root"
    (cd "$HEADERS" && sha256sum --quiet -c "$root/tools/smb-s1/headers.sha256")
    reuse=0
    if [[ $variant == direct || $variant == both ]]; then
        patch -s -p1 --batch --fuzz=0 <"$direct"
    fi
    if [[ $variant == socket || $variant == both ]]; then
        patch -s -p1 --batch --fuzz=0 <"$here/$variant.patch"
        reuse=1
    fi
    gcc -std=gnu11 -O1 -Wall -Wextra -Werror -fstack-protector-strong -D_FORTIFY_SOURCE=2 \
        -I"$HEADERS" -Ibuildroot/full-system/samba-s1 -Itools/smb-s1 \
        -pthread -Wl,-z,now,-z,relro -fsanitize=undefined -fno-sanitize-recover=all -no-pie \
        "$here/lifetime.c" -Wl,--wrap=accept4,--wrap=close,--wrap=sendmsg,--wrap=recv \
        -l:libnettle.so.8 -o lifetime
    printf '%s ' "$variant"
    timeout 30 ./lifetime "$reuse" | tee lifetime.txt
    if [[ -n ${S0_IMAGE:-} ]]; then
        bash tools/smb-s1/replay.sh "$S0_IMAGE" "$root/replay"
    fi
done
