# Called only by guest.py inside QEMU -nic none, disposable sda2.
grep -q 'opt01.synthetic=1' /proc/cmdline
umask 077
cmp /mnt/trial /usr/sbin/smartctl
test ! -e /usr/share/smartmontools/drivedb.h
test ! -e /usr/sbin/update-smart-drivedb
/usr/sbin/smartd -V >/dev/null
admin=/usr/libexec/revival/smart-admin
state=/var/lib/revival-state/smart-drivedb
revival-state start
revival-state require
date -u -s '2027-01-01 11:00:00' >/dev/null
"$admin" smart-db
mkdir -m 700 "$state"
hash=$(sha256sum /mnt/update | cut -c1-64)
cp /mnt/update "$state/$hash.h"
cp /mnt/update.asc "$state/$hash.asc"
echo "1 $hash 6398 1798640805 builtin 5528 0 6398" > "$state/state"
chmod 600 "$state/"*
if [ -x /usr/libexec/revival/verify-renewal ]; then
    cd /run/revival-drivedb
    cp /mnt/old.asc candidate.asc
    if /usr/libexec/revival/verify-renewal; then exit 93; fi
    test ! -e verified.gpg
    sed -n '/^-----BEGIN PGP PUBLIC KEY BLOCK-----$/,/^-----END PGP PUBLIC KEY BLOCK-----$/p' /mnt/official.in >candidate.asc
    test "$(/usr/libexec/revival/verify-renewal)" = 1924991999
    cmp verified.gpg /usr/share/revival/smartmontools.gpg
    cp candidate.asc "$state/certificate.asc"
    chmod 600 "$state/certificate.asc"
    echo 'PASS 2025 refused, 2030 verified on ARM'
fi
/etc/init.d/S42revival-smart-db start
"$admin" smart-db > /tmp/db
cat /tmp/db
grep -q '"revision":6398' /tmp/db
echo 'PASS signed 6398 on p2'
echo x >>"$state/$hash.h"
if "$admin" restore; then exit 90; fi
"$admin" smart-db | grep '"source":"builtin"'
cp /mnt/update "$state/$hash.h"
"$admin" restore
"$admin" smart-rollback | grep '"source":"builtin"'
sync
umount /var/lib/revival-state
if "$admin" restore; then exit 91; fi
echo 'PASS corruption, fallback, rollback, p2 loss'
