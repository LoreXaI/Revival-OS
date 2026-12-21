# The managed and autonomous loops are alternatives. Only the hot loop
# is copied from the installed launcher. All policy files are synthetic.
[ -r /proc/qk_idle ] && [ -f /qk.ko ] || exit 1
umask 077
set -f
. /usr/lib/revival/web-access-policy.sh
run=/run/revival-observer-service
store=/var/lib/revival-state/observer
mkdir -m 700 "$store"
chmod 600 /run/interface
echo 8443 >"$store/auto-port"
echo revival-000000000001.local >"$store/hostname"
cp /qk.crt "$store/server.crt"
tls=/usr/sbin/revival-web-tls
settings=/usr/sbin/revival-web-listener
device=eth0
address=@QK_ADDR@
port=8443
label=$(cat /proc/sys/kernel/hostname)
lease=$(web_current_lan)
selection=$("$tls" observer-cycle "$device" "$address" "$label")
tls_digest=${selection##* }
effective=${selection% *}
elapsed=-1
echo 'QK_AUTO_READY'
