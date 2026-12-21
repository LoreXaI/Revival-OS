#!/bin/sh
set -eu
[ -r /proc/qk_idle ] && [ -f /qk.ko ] || exit 1
runtime=/run/web
exec 7>/run/revival-observer-service/worker.lock
flock -n 7
echo managed >/run/revival-observer-service/recovery-intent
mkdir -p "$runtime"
cp /qk.crt "$runtime/server.crt"
cp /qk.crt "$runtime/client-ca.crt"
cp /qk.key "$runtime/server.key"
chgrp -R 1001 "$runtime"
chmod 640 "$runtime"/*
template=/usr/share/revival-observer/lighttpd.conf
sed -e 's/@ADDRESS@/@QK_ADDR@/g;s|@CREDENTIAL_DIR@|/run/web|g;s/^server.port = 8443$/server.port = 9443/' "$template" >/run/mtls
sed -e 's/@ADDRESS@/@QK_ADDR@/g;s|@CREDENTIAL_DIR@|/run/web|g;/^ssl.verifyclient\./d;s|/telemetry\.cgi|/web-session.cgi|' "$template" >/run/native
cat /usr/share/revival-observer/lighttpd-web.conf >>/run/native
start-stop-daemon -S -m -p "$runtime/mtls.pid" -c 1001:1001 -x /usr/sbin/lighttpd -- -D -f /run/mtls 7>&- &
child=$!
echo "eth0 @QK_ADDR@ @QK_NET@ 8443 qkidle.local" >/run/revival-observer-service/endpoint
start-stop-daemon -S -m -p "$runtime/native.pid" -c 1002:1001 -x /usr/sbin/lighttpd -- -D -f /run/native 7>&- &
while kill -0 "$child" 2>/dev/null; do sleep 1; done
exit 1
