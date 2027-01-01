#!/bin/sh
# Run only against the synthetic fixtures in this directory.
set -eu
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
inc=$here/../../../buildroot/full-system/storage-health-native
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
cd "$work"
set -- -std=c11 -O2 -Wall -Wextra -Wformat=2 -Werror -I "$inc" "$here/mock.c"
cc "$@" -o test
./test
if [ -n "${ARM_CC:-}" ]; then
    "$ARM_CC" "$@" -static -o test-arm
    "${QEMU:?}" -cpu arm926 ./test-arm decode
fi
