#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Fresh output directory. SD1 and the source of the legacy binary are read-only.
set -euo pipefail
umask 077
cd "$(dirname "$0")"/..
out=${1:?absolute destination}
[[ "$out" == /* ]]
mkdir "$out"
export QEMU_LD_PREFIX=$P1 NETTLE_LIB=-l:libnettle.so.8
flags=(-O2 -Wall -Wextra -Werror -std=c11)
# Reproduce the pinned historical SD1 from its original shell oracle.
sh "$OBSERVER/standby_diagnostic/prepare.sh" "$LEG/storage-protection.sh" "$out/sd1"
for platform in host arm; do
    export CPPFLAGS="-I$HEADERS -DSTORAGE_BARRIER"
    if [[ "$platform" = host ]]; then
        export CC=cc CFLAGS="" JSON_PREFIX=$HOSTJSON RUNNER="" LDFLAGS=""
    else
        export CC=$ARMCC CFLAGS="-static -D_FILE_OFFSET_BITS=64" JSON_PREFIX=$ARMJSON
        export RUNNER="$QARM -cpu arm926" LDFLAGS="-L$P1/usr/lib -Wl,-rpath-link,$P1/lib"
    fi
    sh "$out/sd1/protocol/build.sh" fixture "$out/sd-$platform"
    python3 -B test-gate-transaction.py --legacy-dir "$LEG" --sd1-tree "$out/sd1" \
      --sd1 "$out/sd-$platform" --sd1-barrier | tee "$out/$platform.log"
    python3 -B test-gate-proof.py | tee "$out/proof-$platform.log"
    # RUNNER and CFLAGS are intentional word lists.
    for flavor in regular cuts; do
        extra=()
        if [[ "$flavor" = cuts ]]; then extra=(-DSYS01_TEST); fi
        "$CC" "${flags[@]}" $CFLAGS "${extra[@]}" -I"$JSON_PREFIX/include" storage-protection.c \
          "$JSON_PREFIX/lib/libjansson.a" -o "$out/$platform-$flavor"
    done
    python3 -B qualification/stress.py $RUNNER "$out/$platform-cuts" | tee "$out/stress-$platform.log"
    for suite in test-generation test-policy-handoff test-storage-protection; do
        python3 -B "$suite.py" $RUNNER "$out/$platform-regular" >"$out/$suite-$platform.log"
    done
    unset CC CFLAGS RUNNER LDFLAGS CPPFLAGS
done
cmp "$out/host.log" "$out/arm.log"
cmp "$out/proof-host.log" "$out/proof-arm.log"
python3 -B test-generation-sampler.py "$out/host-regular" "$QARM" "$out/arm-regular" >"$out/sampler.log"
python3 -B test-storage-protection-actions.py
python3 -B test-admission.py
echo 'PASS replay'
