# SPDX-License-Identifier: GPL-3.0-or-later
[ "$$" = 1 ] && [ -f /qk-web ] || exit 1
ip4=@ADDR@
r=/run/revival-discovery
mkdir -p "$r/services" /run/revival-smb
echo "eth0 $ip4 qkidle" >"$r/current"
echo "eth0 $ip4 @NET@ 8443 revival-000000000001.local" >"$run/endpoint"
chmod 644 "$run/endpoint"
/usr/sbin/smbd smb "$ip4" &
smb=$!
echo "$smb" > /run/revival-smb/managed.pid
/web web "$ip4" &
web=$!
/usr/sbin/avahi-daemon idle "$ip4" &
echo $! >"$r/avahi.pid"
/usr/sbin/wsdd2 idle "$ip4" &
echo $! >"$r/wsdd2.pid"
sleep 1
kill -0 "$smb"
kill -0 "$web"
counter() {
    while read -r key count rest; do
        if [ "$key" = processes ]; then births=$count; break; fi
    done </proc/stat
    read -r pid comm state parent group sid tty fg flags min cmin maj cmaj u s cu cs rest </proc/1/stat
    ticks=$((u+s+cu+cs))
}
/stock refresh
grep -q '<port>445</port>' "$r/services/smb.service"
grep -q '<port>8443</port>' "$r/services/https.service"
cp "$r/services/smb.service" /smb.ref
cp "$r/services/https.service" /https.ref
for v in stock helper helper stock; do
    counter
    saved=$births
    cpu=$ticks
    for i in 1 2 3 4 5 6 7 8; do "/$v" refresh; done
    counter
    echo "DISC $v $((births-saved)) $((ticks-cpu))"
    cmp /smb.ref "$r/services/smb.service"
    cmp /https.ref "$r/services/https.service"
done
# This process has the wrong executable for the managed SMB socket.
echo "$web" > /run/revival-smb/managed.pid
/helper refresh
test ! -e "$r/services/smb.service"
test ! -e "$r/wsdd2.pid"
cmp /https.ref "$r/services/https.service"
kill "$web"
wait "$web" || :
/helper refresh
test ! -e "$r/services/https.service"
echo DISC_OK
/bin/busybox reboot -f
