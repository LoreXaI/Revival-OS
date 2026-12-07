#!/bin/sh
# Exercise the installed SMB3 policy with a private authenticated loopback listener.
set -eu
umask 077
export LC_ALL=C
port=15445
template=${1:-/etc/revival/smb-read-only.conf}
awk '$2=="/run" && $3=="tmpfs" {found=1} END{exit !found}' /proc/mounts
test -z "$(netstat -lnt | awk -v p=":$port" '$4 ~ (p "$")')"
lab=$(mktemp -d /run/revival-signing.XXXXXXXX)
conf=$lab/smb.conf
daemon_pid=
client_pid=
cleanup() {
    if [ -n "$client_pid" ]; then kill "$client_pid" 2>/dev/null || :; wait "$client_pid" 2>/dev/null || :; fi
    if [ -n "$daemon_pid" ]; then kill "$daemon_pid" 2>/dev/null || :; wait "$daemon_pid" 2>/dev/null || :; fi
    exec 3>&-
    case "$lab" in /run/revival-signing.????????) rm -r -- "$lab";; esac
}
trap cleanup EXIT
trap 'exit 1' INT TERM HUP
chmod 0711 "$lab"
mkdir "$lab/private" "$lab/state" "$lab/share" "$lab/tmp" "$lab/client-state" "$lab/client-private"
export TMPDIR="$lab/tmp"
chmod 0755 "$lab/state" "$lab/client-state"
chown revival:revival "$lab/share"
chmod 0750 "$lab/share"
su -s /bin/sh -c "test -w '$lab/share'" revival
client_conf=$lab/client.conf
cat > "$client_conf" <<CONF
[global]
    private dir = $lab/client-private
    state directory = $lab/client-state
    cache directory = $lab/client-state
    lock directory = $lab/client-state
    pid directory = $lab/client-state
    ncalrpc dir = $lab/client-state/ncalrpc
    logging = file
    log file = $lab/client-state/log.client
CONF
# Preserve the installed global signing/encryption/guest policies. Adapt only
# paths and port. The small second share permits a signed-only data connection.
sed -e "s|/run/revival-smb/|$lab/|g" -e "s|/srv/revival/data|$lab/share|g" \
    -e "s|smb ports = 445|smb ports = $port|" -e 's|logging = syslog|logging = file|' "$template" > "$conf"
cat >> "$conf" <<CONF

[signed]
    path = $lab/share
    server smb encrypt = if_required
    read only = yes
    valid users = revival
    guest ok = no
CONF
testparm -s "$conf" > "$lab/parsed" 2>&1 || { cat "$lab/parsed"; exit 2; }
param() { testparm -s "$conf" "--parameter-name=$1" 2>/dev/null; }
echo "Policy signing=$(param 'server signing') preference=$(param 'server smb3 signing algorithms') min=$(param 'server min protocol') max=$(param 'server max protocol')"
case "$(param 'server signing')" in mandatory|required) :;; *) exit 2;; esac
test "$(param 'server smb3 signing algorithms')" = 'AES-128-CMAC, AES-128-GMAC, HMAC-SHA256'
grep -Eq '^[[:space:]]*server min protocol = SMB3_11$' "$conf"
grep -Eq '^[[:space:]]*server max protocol = SMB3_11$' "$conf"
default_offer=$(testparm -s "$client_conf" '--parameter-name=client smb3 signing algorithms' 2>/dev/null)
echo "Stock client algorithm list: $default_offer"
test "$default_offer" = 'AES-128-GMAC, AES-128-CMAC, HMAC-SHA256'
echo "PASS stock client offer $default_offer"
echo "PASS server signing $(param 'server signing') offer $(param 'server smb3 signing algorithms')"
password=$(od -An -N24 -tx1 /dev/urandom | tr -d ' \n')
printf 'username=revival\npassword=%s\n' "$password" > "$lab/auth"
printf '%s\n%s\n' "$password" "$password" | smbpasswd -c "$conf" -s -a revival >/dev/null
unset password
dd if=/dev/urandom of="$lab/share/sample" bs=65536 count=2 2>/dev/null
chmod 0644 "$lab/share/sample"
mkfifo "$lab/stdin"
setsid env REVIVAL_CCM_LAB=afalg /usr/libexec/revival/samba-cesa/smbd -F --no-process-group -s "$conf" > "$lab/server.log" 2>&1 &
daemon_pid=$!
i=0
while ! netstat -lnt | awk -v p="127.0.0.1:$port" '$4==p {f=1} END{exit !f}'; do
    i=$((i+1)); if [ "$i" -gt 20 ] || ! kill -0 "$daemon_pid" 2>/dev/null; then cat "$lab/server.log"; exit 2; fi
    sleep 1
done
grep -Fq '/usr/lib/revival/samba-cesa/libgnutls.so.30' "/proc/$daemon_pid/maps"
echo "PASS private smbd, installed GnuTLS, 127.0.0.1:$port"
smb() {
    share=$1; shift
    smbclient -s "$client_conf" "//127.0.0.1/$share" -p "$port" -A "$lab/auth" --use-kerberos=off \
        '--option=client min protocol=SMB3_11' '--option=client max protocol=SMB3_11' "$@"
}
session() {
    label=$1 share=$2 encryption=$3 signing=$4; shift 4
    rm -f -- "$lab/received"
    # Launch the executable directly so the shell owns the PID held for cleanup.
    smbclient -s "$client_conf" "//127.0.0.1/$share" -p "$port" -A "$lab/auth" --use-kerberos=off \
        '--option=client min protocol=SMB3_11' '--option=client max protocol=SMB3_11' "$@" \
        < "$lab/stdin" > "$lab/client.log" 2>&1 &
    client_pid=$!
    exec 3>"$lab/stdin"
    printf 'get sample %s\n' "$lab/received" >&3
    i=0
    until [ -s "$lab/received" ] && cmp -s "$lab/received" "$lab/share/sample"; do
        i=$((i+1)); if [ "$i" -gt 20 ] || ! kill -0 "$client_pid" 2>/dev/null; then cat "$lab/client.log"; exit 2; fi
        sleep 1
    done
    row=$(smbstatus -s "$conf" -S 2>/dev/null | awk -v s="$share" '$1==s {print}')
    if ! printf '%s\n' "$row" | awk -v e="$encryption" -v s="$signing" '$(NF-1)==e && $NF==s {ok=1} END{exit !ok}'; then
        echo "FAIL $label unexpected share state $row"; exit 2
    fi
    pid=$(printf '%s\n' "$row" | awk '{print $2}')
    smbstatus -s "$conf" -p 2>/dev/null | awk -v p="$pid" '$1==p && /SMB3_11/ {ok=1} END{exit !ok}'
    printf 'quit\n' >&3; exec 3>&-
    wait "$client_pid"; client_pid=
    echo "PASS $label $row dialect=SMB3_11 payload=$(sha256sum "$lab/received" | cut -d' ' -f1)"
}
session stock-client signed - AES-128-CMAC --client-protection=sign '--option=client smb encrypt=off'
session gmac-only signed - AES-128-GMAC --client-protection=sign '--option=client smb encrypt=off' '--option=client smb3 signing algorithms=AES-128-GMAC'
session encrypted data AES-128-CCM AES-128-CMAC --client-protection=encrypt
if smb signed --client-protection=sign -c "put $lab/share/sample denied" > "$lab/error" 2>&1; then exit 3; fi
grep -Eq 'NT_STATUS_(ACCESS_DENIED|MEDIA_WRITE_PROTECTED)' "$lab/error"
test ! -e "$lab/share/denied"
if smbclient -s "$client_conf" //127.0.0.1/signed -p "$port" -N -U '%' -c ls > "$lab/error" 2>&1; then exit 3; fi
grep -Eq 'NT_STATUS_(ACCESS_DENIED|LOGON_FAILURE)' "$lab/error"
if smb signed --client-protection=off '--option=client signing=disabled' '--option=client smb encrypt=off' -c ls > "$lab/error" 2>&1; then
    # Some SMB3 clients enforce the server requirement even when signing is disabled locally.
    session unsigned-request-upgraded signed - AES-128-CMAC --client-protection=off '--option=client signing=disabled' '--option=client smb encrypt=off'
else
    grep -Ei 'sign|NT_STATUS_(ACCESS_DENIED|INVALID_PARAMETER|NOT_SUPPORTED)' "$lab/error" | tail -1
    echo 'PASS client requesting unsigned session refused'
fi
echo 'PASS read-only share rejects PUT and anonymous access'
cleanup
trap - EXIT INT TERM HUP
test ! -e "$lab"
test -z "$(netstat -lnt | awk -v p=":$port" '$4 ~ (p "$")')"
echo 'PASS fixture directory and listener removed'
