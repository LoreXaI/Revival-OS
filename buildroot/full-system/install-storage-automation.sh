#!/bin/sh
# Integrate the storage schedule and native event monitor in a staging tree.
set -eu
[ "$#" -eq 2 ]
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
target=$(realpath -e -- "$1")
[ "$target" != / ]
sh "$here/storage-events/install-storage-events.sh" "$target"
sh "$here/storage-maintenance/install-storage-maintenance.sh" "$target" "$2"
sh "$here/storage-protection/install-storage-protection.sh" "$target" "$2"
install -D -m 0755 "$here/storage-policy/S46revival-storage-maintenance" \
    "$target/etc/init.d/S46revival-storage-maintenance"
crontab=$target/etc/cron/crontabs/root
if [ -f "$crontab" ]; then
    sed -i '\|^\*/5 \* \* \* \* /usr/sbin/revival-storage-maintenance tick$|d' "$crontab"
fi
for entry in '* * * * * /usr/sbin/revival-storage-events sample' \
    '1-59/5 * * * * /usr/sbin/revival-storage-maintenance tick'; do
    if ! grep -Fqx -- "$entry" "$crontab"; then
        printf '%s\n' "$entry" >>"$crontab"
    fi
done
chmod 0600 "$crontab"
