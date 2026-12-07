#!/bin/sh
set -eu

here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
target=$1
sh "$here/../phase5/service-defaults.sh" "$target"
if [ -f "$target/etc/init.d/S40network" ]; then
    mv "$target/etc/init.d/S40network" "$target/usr/lib/revival/manual-init/"
fi

sh "$here/install-network.sh" "$target"
install -D -m 0644 "$here/syslogd.conf" "$target/etc/default/syslogd"
install -D -m 0755 "$here/revival-log-snapshot" "$target/usr/sbin/revival-log-snapshot"
install -D -m 0644 "$here/smb-read-only.conf" "$target/etc/revival/smb-read-only.conf"
install -D -m 0755 "$here/revival-smb-read-only" "$target/usr/sbin/revival-smb-read-only"
install -D -m 0755 "$here/S52revival-smb" "$target/etc/init.d/S52revival-smb"
install -d -m 0755 "$target/srv" "$target/srv/revival" "$target/srv/revival/data"
install -D -m 0755 "$here/revival-raid-read-only" "$target/usr/sbin/revival-raid-read-only"
sh "$here/install-state.sh" "$target"
sh "$here/install-rtc-time.sh" "$target"
sh "$here/install-raid-startup.sh" "$target"
test -x "$target/usr/sbin/dropbear"
ln -sfn ../usr/sbin/dropbear "$target/sbin/dropbear"

# Administration uses the provisioned Ed25519 key. Disable password console login.
sed -i 's/^root:[^:]*:/root:*:/' "$target/etc/shadow"
