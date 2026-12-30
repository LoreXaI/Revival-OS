#!/bin/sh
# Stage the verified, opt-in A125 display and status hooks in an offline root.
set -eu
export LC_ALL=C
[ "$#" -eq 2 ] || { printf '%s\n' 'Usage: install-lcd.sh STAGED_ROOT QCONTROL_ARM' >&2; exit 2; }
target=$(realpath -e -- "$1")
arm=$(realpath -e -- "$2")
[ "$target" != / ]
test -f "$arm"
readelf -h "$arm" | grep -Eq 'Machine:[[:space:]]+ARM'
# Catch stale polling and fixture inputs before editing the root. This is
# a compatibility check only. Verify release hashes against the build record.
for marker in lcd-monitor /run/revival-lcd /run/revival-orderly-power/status \
    /run/revival-thermal /run/revival-storage-health /run/revival-storage-events; do
    grep -aFq -- "$marker" "$arm" || {
        printf '%s\n' 'Expected A125 event monitor with production /run paths.' >&2
        exit 1
    }
done
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
runtime=$target/usr/libexec/revival/chassis
inittab=$target/etc/inittab
# This profile reserves UART0 for the panel. Remove the Buildroot serial getty.
sed -i '/^[[:space:]]*ttyS0::respawn:.*\/getty .*# GENERIC_SERIAL$/d' "$inittab"
if grep -Eq '^[[:space:]]*[^#[:space:]].*( |/|:)ttyS0( |:|$)|^[[:space:]]*ttyS0:' "$inittab"; then
    printf '%s\n' 'LCD profile requires removing the remaining UART0 console entries.' >&2
    exit 1
fi
install -D -m 0755 "$arm" "$runtime/qcontrol-lcd"
for entry in lcd-worker lcd-phase; do
    install -D -m 0755 "$here/$entry" "$runtime/$entry"
done
for entry in lcd-hardware.sh a125-power.lua a125-monitor.lua; do
    install -D -m 0644 "$here/$entry" "$runtime/$entry"
done
for entry in S29revival-lcd S99revival-lcd-ready; do
    install -D -m 0755 "$here/$entry" "$target/etc/init.d/$entry"
done
if [ -x "$target/usr/sbin/revivalctl" ]; then
    config=$target/usr/libexec/revival/config
    install -D -m 0644 "$here/domain.json" "$config/domains/lcd.json"
    install -D -m 0755 "$here/config-adapter" "$config/adapters/lcd"
fi
