#!/bin/busybox sh
# SPDX-License-Identifier: GPL-3.0-or-later
set -efu
[ "$$" = 1 ] && [ -f /qk-web ] || exit 1
export PATH=/bin LC_ALL=C
mount -t proc proc /proc
grep -qw qk_web=1 /proc/cmdline
mount -t sysfs sysfs /sys
mount -t tmpfs tmpfs /run
umask 077
ip link set eth0 up
ip addr add @ADDR@/24 dev eth0
hostname qkidle
run=/run/revival-observer-service
store=/var/lib/revival-state/observer
mkdir "$run" "$store"
echo 'eth0 @ADDR@ dhcp' >/run/interface
echo 8443 >"$store/auto-port"
echo revival-000000000001.local >"$store/hostname"
# Opaque input to sha256sum only. This experiment starts no server.
cp /opaque "$store/server.crt"
tls=/usr/sbin/revival-web-tls
device=eth0
address=@ADDR@
label=$(cat /proc/sys/kernel/hostname)
elapsed=-1
child=$$
set_policy() {
    cp "/policy-$1" /usr/lib/revival/web-access-policy.sh
    cp "/tls-$1" "$tls"
    . /usr/lib/revival/web-access-policy.sh
}
set_policy base
lease=$(web_current_lan)
selection=$("$tls" observer-cycle "$device" "$address" "$label")
tls_digest=${selection##* }
effective=${selection% *}
[ "$effective" = '8443 auto' ] && [ "${#tls_digest}" = 64 ] || exit 2
snapshot() {
    while read -r key count rest; do
        if [ "$key" = processes ]; then births=$count; break; fi
    done </proc/stat
    read -r pid comm state parent group sid tty fg flags min cmin maj cmaj u s cu cs rest </proc/1/stat
    ticks=$((u+s+cu+cs))
}
cycle() {
    # Insert the complete body of the launcher in steady state.
@LOOP@
}
echo QK_WEB_READY
for variant in @ORDER@; do
    set_policy "$variant"
    snapshot
    p0=$births
    c0=$ticks
    cycle
    snapshot
    echo "WEB_ROW $variant $((births-p0)) $((ticks-c0))"
done
. /checks.sh
echo QK_WEB_DONE
/bin/busybox reboot -f
