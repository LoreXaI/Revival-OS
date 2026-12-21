#!/bin/sh
# Usage: sh replay.sh ORIGINAL_REPO [QEMU_ARM ARM_SYSROOT]
# Requires a writable TMPDIR outside the source tree. No image changes.
set -eu
[ "$#" = 1 ] || [ "$#" = 3 ] || exit 2
: "${TMPDIR:?use a private writable scratch directory}"
root=$(CDPATH= cd -- "$1" && pwd)
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
tmp=$(mktemp -d "$TMPDIR/telemetry.XXXXXXXX")
trap 'rm -rf -- "$tmp"' EXIT
trap 'exit 1' INT TERM HUP
(
    cd "$root"
    sha256sum -c - <<'SUMS'
cc633d8d5854f4ea83d0da70f92a66ab0cf9b0b5a824b26795531434e0c4aaa3  ui/phase4/telemetry.c
bd75c497624ef914e6086221b4c9ac6bb6b43c7f38d9b2bb5bfe96630ada55d3  buildroot/package/revival-lan-observer/telemetry-cgi
222e3d45c699b29430c56d3b525e0ae035dee57abdc26adcaa434fab0efe6222  buildroot/full-system/storage-events/storage-alert-cache.sh
SUMS
    cp --parents ui/phase4/telemetry.c buildroot/package/revival-lan-observer/telemetry-cgi "$tmp"
)
(
    cd "$tmp"
    if [ -n "${ARM_CC:-}" ]; then
        "$ARM_CC" -O2 -std=c11 -Wall -Wextra -Werror ui/phase4/telemetry.c -o stock
        echo 'fdac8310f6bd383b3143e1f12a8835dd85a7384e11811b095349f1a18fb4257e  stock' | sha256sum -c -
    fi
    patch --fuzz=0 --batch --forward -p1 < "$here/telemetry.patch"
    cp ui/phase4/telemetry.c buildroot/package/revival-lan-observer/telemetry-cgi "$here/test-telemetry.py" .
    sha256sum -c - <<'SUMS'
0599d8e7b77a8e26dffc5618395c550faff607f8b1501dd70ca0e489625d561b  telemetry-cgi
4c3b8f02ccd413aac93db0dfdacb847a159a180f9088f0d25e47e2a54c8b5493  telemetry.c
SUMS
    if [ -n "${ARM_CC:-}" ]; then
        "$ARM_CC" -O2 -std=c11 -Wall -Wextra -Werror telemetry.c -o candidate
        echo '41b67691966f88ba1a7654ac59e1a838ec13aa6359ad61e4498fccd7da572a30  candidate' | sha256sum -c -
    fi
)
python3 -B "$tmp/test-telemetry.py" "$@"
