#!/bin/sh
# Offline. No installation. Write only to a new private destination.
set -eu
umask 077
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
src=$here/../../buildroot/full-system/storage-health-native
out=$1
image=$2
mkdir -m 700 "$out"
mkdir "$out/kit"
python3 -B "$src/generate.py" "$out"
build() {
    "$CC" -std=c11 -O2 -Wall -Wextra -Wformat=2 -Werror -s -fstack-protector-strong -I"$src" "$@"
}
build "$src/health.c" -o "$out/policy"
build -DHEALTH_PASSIVE "$src/health.c" -o "$out/energy"
build -DHEALTH_TRACE "$here/check.c" -o "$out/kit/check"
build "$here/passive/mock.c" -o "$out/kit/mock"
build "$here/passive/bench.c" -o "$out/kit/bench"
build -shared -fPIC "$here/startup/reply.c" -o "$out/kit/reply.so"
if [ -n "${HEADERS:-}" ]; then
    build -DHEALTH_NETTLE -I"$HEADERS" "$src/health.c" -L"$ROOTFS/usr/lib" -l:libnettle.so.8 -o "$out/identity"
fi
for v in policy energy; do
    python3 -B "$here/ram/build.py" "$CC" "$image" "$out/$v" "$out/$v-ram"
done
cp "$here/ram/keeper-check.sh" "$out/kit/"
cp "$out/energy-ram/keeper" "$out/kit/keeper"
cp "$out/energy" "$out/kit/trial"
cp "$out/policy-ram/keeper" "$out/kit/keeper-p"
cp "$out/policy" "$out/kit/trial-p"
(cd "$out" && sha256sum policy energy policy-ram/keeper energy-ram/keeper kit/* > SHA256SUMS)
