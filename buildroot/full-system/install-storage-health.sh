#!/bin/sh
set -eu

here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
target=$1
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
