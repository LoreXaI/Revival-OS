#!/bin/sh
set -eu

here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
[ "$#" -eq 1 ] || [ "$#" -eq 2 ]
target=$(realpath -e -- "$1")
[ "$target" != / ]
# The shell-only host fixtures have no thermal checkpoint or ARM compiler.
# In a release, only the thermal checkpoint uses the native sampler.
if [ "$#" -eq 2 ]; then
    src=$here/storage-health-native
    build=$(mktemp -d)
    trap 'rm -r -- "$build"' EXIT
    python3 -B "$src/generate.py" "$build"
    cc=$2
    set --
    case "${REVIVAL_POWER_NATIVE:-0}" in
      0) ;;
      1)
        "$cc" -std=c11 -O2 -Wall -Wextra -Werror -s -fstack-protector-strong \
          -ffunction-sections -fdata-sections -Wl,--gc-sections "$src/power.c" -o "$build/power"
        install -D -m 0755 "$build/power" "$target/usr/libexec/revival/storage-power"
        set -- -DHEALTH_PASSIVE ;;
      *) exit 2 ;;
    esac
    "$cc" -std=c11 -O2 -Wall -Wextra -Wformat=2 -Werror -s -fstack-protector-strong \
        "$@" "$src/health.c" -o "$build/health"
    LC_ALL=C readelf -h "$build/health" | grep -Eq 'Machine:[[:space:]]+ARM'
    install -D -m 0755 "$build/health" "$target/usr/sbin/revival-storage-health-c"
    for name in health-policy.sh health-compat.sh; do
        install -D -m 0644 "$build/$name" "$target/usr/libexec/revival/$name"
    done
fi
install -D -m 0755 "$here/revival-storage-health" "$target/usr/sbin/revival-storage-health"
install -D -m 0755 "$here/S43revival-storage-health" "$target/etc/init.d/S43revival-storage-health"
for library in storage-topology.sh storage-settings.sh storage-smart.sh storage-smart-decode.awk storage-smart-history.awk defaults.tsv; do
    name=$library
    if [ "$library" = defaults.tsv ]; then name=storage-defaults.tsv; fi
    install -D -m 0644 "$here/storage-policy/$library" "$target/usr/lib/revival/$name"
done
install -D -m 0755 "$here/storage-policy/maintenance" "$target/usr/libexec/revival/config/adapters/maintenance"
install -D -m 0644 "$here/storage-policy/maintenance.json" "$target/usr/libexec/revival/config/domains/maintenance.json"

install -d -m 0755 "$target/etc/cron/crontabs"
crontab=$target/etc/cron/crontabs/root
entry='*/5 * * * * /usr/sbin/revival-storage-health sample'
if ! grep -Fxq "$entry" "$crontab" 2>/dev/null; then
    printf '%s\n' "$entry" >>"$crontab"
fi
chmod 0600 "$crontab"
