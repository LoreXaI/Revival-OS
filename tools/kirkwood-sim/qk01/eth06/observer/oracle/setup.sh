# In a fresh private fixture directory only. Use sh setup.sh.
set -eu
umask 077
mkdir mock
cd mock
mkdir -p proc/407 proc/irq/30 proc/net proc/sys/kernel/random \
    sys/kernel sys/class/net/eth0 sys/fs/ext4/md0 sys/block/md0/md \
    run/revival-storage-maintenance run/revival-storage-health \
    run/revival-storage-protection run/revival-smb
md=sys/block/md0/md
put() { printf '%s\n' "$2" > "$1"; }
statline() {
    # PID, comm, state, ppid, pgrp, 16 fields, start, tail.
    put proc/"$1"/stat "$1 ($2) S 1 $3 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 $4 0 0"
}
statline 407 monitor 407 1000
put proc/uptime '3210.50 25.11'
put proc/mounts '/dev/md0 /srv/revival/data ext4 rw,nodev 0 0'
put run/revival-storage-protection/gate 'v1 3200 0 0 0 0 0'
put "$md"/sync_action idle
put "$md"/level raid1
put "$md"/raid_disks 2
put "$md"/sync_min 0
put "$md"/sync_max max
put "$md"/sync_speed_min '1000 (system)'
put "$md"/sync_speed_max '200000 (system)'
put "$md"/degraded 0
put "$md"/mismatch_cnt 0
put sys/fs/ext4/md0/errors_count 0
put run/thermal ready
put run/revival-storage-maintenance/status.json '{"status":"idle"}'
put run/revival-smb/managed.pid 2061
put proc/net/tcp '0: 12345678:01BD 0 0A 0 0 0 0 0 2227
1: 12345678:05A5 0 0A 0 0 0 0 0 123456'
put proc/net/tcp6 ''
master() {
    mkdir -p proc/"$1"/fd
    statline "$1" "$2" "$1" "$3"
    put proc/"$1"/comm "$2"
    ln -s "$4" proc/"$1"/exe
    i=10
    while test "$i" -lt 25; do
        ln -s "pipe:[$i]" proc/"$1"/fd/"$i"
        i=$((i+1))
    done
    ln -s "socket:[$5]" proc/"$1"/fd/25
}
master 2061 smbd 3716 ./mock/usr/libexec/revival/samba-s1/smbd 2227
master 12345 revival-lab-smb 123456 ./mock/run/revival-idle.XXXXXX/samba/revival-lab-smb 123456
put proc/12345/maps './mock/usr/lib/revival/samba-cesa/libgnutls.so.30'
mkdir proc/2062 proc/12346
statline 2062 smbd 2061 3717
statline 12346 revival-lab-smb 12345 123457
put run/smbd '2061 2062'
put run/revival-lab-smb '12345 12346'
put sys/kernel/notes fixture
put sys/class/net/eth0/carrier 1
put run/revival-storage-health/protection-input 'fixture
81 x spinning 3200 x passed good x x
82 x spinning 3190 x passed good x x'
mkdir sys/block/md0/slaves
for i in 0 1; do
    mkdir -p "$md"/rd"$i"/block
    put "$md"/rd"$i"/state in_sync
    put "$md"/rd"$i"/diskseq "$((81+i))"
    ln -s "../md/rd$i/block" sys/block/md0/slaves/disk"$i"
done
put proc/sys/kernel/random/boot_id boot-test
put sys/block/md0/diskseq 80
put "$md"/uuid md-test
put proc/irq/30/spurious 'count 0
unhandled 0
last_unhandled 0 ms'
