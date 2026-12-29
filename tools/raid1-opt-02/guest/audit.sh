# Appended only to the diagnostic md0 guest.
params=/sys/module/raid1/parameters
sample() {
    echo "$2" > "$params/inj"
    clean_check "$3"
    echo "BOOK $1 $(cat "$params/book")"
}
echo "BASE $(cat "$params/book")"
sample normal 0 check
mkdir /tmp/load
mount -t tmpfs -o size=160m tmpfs /tmp/load
awk '/^MemAvailable:/{print "AVAIL before",$2}' /proc/meminfo
dd if=/dev/zero of=/tmp/load/block bs=1M count=144
sha256sum /tmp/load/block >/tmp/reference
awk '/^MemAvailable:/{print "AVAIL during",$2}' /proc/meminfo
sample load 0 check
sample refuse 1 check
sample partial 2 check
sample repair 0 repair
sha256sum -c /tmp/reference
umount /tmp/load
sample after 0 check
sample repeat 0 check
awk '/^MemAvailable:/{print "AVAIL after",$2}' /proc/meminfo
echo AUDIT-PASS
