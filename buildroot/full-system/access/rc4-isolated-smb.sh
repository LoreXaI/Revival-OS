#!/bin/sh
# Run only after approval for the ephemeral RC4 permissions fixture.
set +x
set -eu
umask 077
export PATH=/usr/sbin:/usr/bin:/sbin:/bin LC_ALL=C
unset LD_LIBRARY_PATH LD_PRELOAD LD_AUDIT

fail() { printf '%s\n' "$1" >&2; exit 1; }
test "$(id -u)" = 0 || fail 'Richiesto l’amministratore locale'
test "$(cat /etc/revival/release)" = 1.0-stable-rc4 || fail 'Attesa RC4'
test "$(uname -r)" = 6.12.119-hw1-revival-direct-services || fail 'Atteso il kernel HW1'
awk '$4=="/" && $5=="/run" && $6~/^rw(,|$)/ {
    for(i=7; i<NF; i++) if ($i=="-" && $(i+1)=="tmpfs") ok=1
} END {exit !ok}' /proc/self/mountinfo || fail 'Atteso /run su tmpfs'
netstat -lnt | awk '$4~/[.:]1445$/ {live=1} END {exit live+0}' ||
    fail 'Porta di collaudo 1445 gia in uso'
for principal in daemon operator; do
    awk -F: -v account="$principal" '$1==account && $3>0 && $7=="/bin/false"{ok=1} END{exit !ok}' /etc/passwd ||
        fail 'Identita di servizio di collaudo non disponibile'
done
[ "$(id -u revival)" -gt 0 ] || fail 'Utente filesystem revival non valido'

scope=$(mktemp -d /run/revival-smb-rc4.XXXXXX)
pid= birth=
proc_ids() {
    awk '{ sub(/^[0-9]+ \(.*\) /,""); if ($20~/^[0-9]+$/) print $3,$4,$20 }' "/proc/$1/stat" 2>/dev/null
}

owned() {
    [ -n "$pid" ] && [ -n "$birth" ] &&
        [ "$(readlink "/proc/$pid/exe" 2>/dev/null)" = /usr/sbin/smbd ] &&
        [ "$(proc_ids "$pid")" = "$pid $pid $birth" ] &&
        tr '\000' '\n' <"/proc/$pid/cmdline" | grep -Fxq -- "$scope/lab.conf"
}

cleanup() {
    status=$?
    trap - EXIT
    trap '' HUP INT TERM
    set +e
    if owned; then
        kill -TERM "-$pid"
        for attempt in 1 2 3 4 5; do
            owned || break
            sleep 1
        done
    fi
    rm -f -- "$scope/read.auth" "$scope/write.auth"
    if { [ -n "$pid" ] && [ -d "/proc/$pid" ]; } ||
        ! netstat -lnt | awk '$4=="127.0.0.1:1445" {live=1} END {exit live+0}'; then
        printf 'Pulizia da verificare per la fixture %s\n' "$scope" >&2
        exit 1
    fi
    rm -r -- "$scope" || exit 1
    [ ! -e "$scope" ] || exit 1
    if [ "$status" = 0 ]; then
        printf '%s\n' 'PASS SMB3.1.1 cifrato in loopback, permessi, integrita e pulizia della fixture'
    fi
    exit "$status"
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM

mkdir "$scope/private" "$scope/state" "$scope/lock" "$scope/cache" "$scope/share"
chmod 0711 "$scope"
chown revival:revival "$scope/share"
printf '%s\n' 'Revival RC4 isolated SMB fixture' >"$scope/share/sample"
chmod 0644 "$scope/share/sample"
cat >"$scope/lab.conf" <<CONFIG
[global]
    workgroup = WORKGROUP
    netbios name = RC4SMBTEST
    server role = standalone server
    server min protocol = SMB3_11
    server max protocol = SMB3_11
    server smb encrypt = required
    map to guest = Never
    passdb backend = tdbsam
    disable netbios = yes
    smb ports = 1445
    interfaces = 127.0.0.1
    bind interfaces only = yes
    hosts allow = 127.0.0.1
    private dir = $scope/private
    state directory = $scope/state
    cache directory = $scope/cache
    lock directory = $scope/lock
    pid directory = $scope/state
    ncalrpc dir = $scope/state/ncalrpc
    logging = file
    log file = $scope/state/log.smbd

[rc4-permissions]
    path = $scope/share
    read only = no
    valid users = daemon, operator
    read list = daemon
    force user = revival
    guest ok = no
CONFIG
testparm -s "$scope/lab.conf" >"$scope/parse.log" 2>&1 ||
    fail 'Configurazione isolata Samba rifiutata'
provision() {
    local name=$1 auth=$2 password
    password=$(od -An -N 24 -tx1 /dev/urandom | tr -d ' \n')
    [ "${#password}" = 48 ] || return 1
    printf '%s\n%s\n' "$password" "$password" |
        smbpasswd -c "$scope/lab.conf" -s -a "$name" >/dev/null 2>&1 || return 1
    printf 'username = %s\npassword = %s\n' "$name" "$password" >"$scope/$auth"
}
provision daemon read.auth || fail 'Credenziale fixture di lettura non creata'
provision operator write.auth || fail 'Credenziale fixture di scrittura non creata'

setsid /usr/sbin/smbd -F --no-process-group -s "$scope/lab.conf" \
    </dev/null >"$scope/server.log" 2>&1 &
pid=$!
for attempt in 1 2 3 4 5 6 7 8; do
    set -- $(proc_ids "$pid")
    if [ "$#" = 3 ] && [ "$1:$2" = "$pid:$pid" ]; then birth=$3; fi
    if owned && netstat -lnt | awk '$4=="127.0.0.1:1445" {ok=1} END {exit !ok}'; then break; fi
    sleep 1
done
owned && netstat -lnt | awk '
    $4=="127.0.0.1:1445" {ok=1}
    $4~/[.:]1445$/ && $4!="127.0.0.1:1445" {bad=1}
    END {exit !(ok && !bad)}' || fail 'Listener isolato non verificato'

client() {
    local auth=$1 request=$2
    smbclient -s /dev/null //127.0.0.1/rc4-permissions -p 1445 -A "$scope/$auth" \
        --use-kerberos=off --client-protection=encrypt \
        '--option=client min protocol=SMB3_11' '--option=client max protocol=SMB3_11' \
        -c "$request" >"$scope/client.log" 2>&1
}
client read.auth "get sample $scope/readback" &&
    cmp -s "$scope/readback" "$scope/share/sample" || fail 'Lettura del campione fallita'
if client read.auth "put $scope/readback denied"; then fail 'Scrittura inattesa dal lettore'; fi
grep -q 'NT_STATUS_ACCESS_DENIED' "$scope/client.log" && [ ! -e "$scope/share/denied" ] ||
    fail 'Rifiuto del lettore non dimostrato'
client write.auth "put $scope/readback allowed" &&
    cmp -s "$scope/share/sample" "$scope/share/allowed" || fail 'Scrittura del campione fallita'
