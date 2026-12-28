# Both endpoints inside the same disposable guest, loopback only.
ifconfig lo 127.0.0.1 up
cp -a /etc /tmp/etc
mount -o bind /tmp/etc /etc
mount -t tmpfs tmpfs /var/lib
mkdir -p /run/lock/subsys /tmp/samba /tmp/smb/private /run/samba /tmp/nfs-read /var/lib/nfs /var/lib/samba
cfg=/tmp/smb/smb.conf
cat > "$cfg" <<'CONF'
[global]
workgroup = WORKGROUP
server role = standalone server
server min protocol = SMB3_11
server max protocol = SMB3_11
server smb encrypt = required
smb ports = 445
disable netbios = yes
interfaces = lo
bind interfaces only = yes
passdb backend = tdbsam
private dir = /tmp/smb/private
state directory = /tmp/smb
cache directory = /tmp/smb
lock directory = /tmp/smb
pid directory = /tmp/smb
log file = /tmp/smb/log
[fixture]
path = /tmp/data
valid users = revival
read only = yes
CONF
start_read() {
    echo 4096 > "$md/sync_speed_max"
    echo check > "$md/sync_action"
    grep -qx check "$md/sync_action"
    cat "$md/sync_completed"
}
finish_read() {
    grep -qx check "$md/sync_action"
    cat "$md/sync_completed"
    echo system > "$md/sync_speed_max"
    cmp payload /tmp/transfer
    rm /tmp/transfer
    wait_done
    grep -qx 0 "$md/mismatch_cnt"
    echo "DELIVERY $1"
}
key=$(head -c 18 /dev/urandom | base64)
test -n "$key"
printf '%s\n%s\n' "$key" "$key" | smbpasswd -c "$cfg" -s -a revival
smbd -V
(cd /tmp && smbd -s "$cfg" -D)
sleep 1
start_read
smbclient -s /dev/null //127.0.0.1/fixture -U "revival%$key" --client-protection=encrypt -c 'get payload /tmp/transfer'
finish_read SMB311
kill "$(cat /tmp/smb/smbd.pid)"
printf '%s\n' '/tmp/data 127.0.0.1(ro,no_subtree_check,fsid=43)' > /etc/exports
sh /usr/lib/revival/manual-init/S30rpcbind start
sh /usr/lib/revival/manual-init/S60nfs start
/sbin/mount.nfs 127.0.0.1:/tmp/data /tmp/nfs-read -o vers=3,tcp,nolock,ro
start_read
cp /tmp/nfs-read/payload /tmp/transfer
finish_read NFS3
umount /tmp/nfs-read
rpc.nfsd 0
sh /usr/lib/revival/manual-init/S60nfs stop
exportfs -f
sh /usr/lib/revival/manual-init/S30rpcbind stop
umount /var/lib
umount /etc
