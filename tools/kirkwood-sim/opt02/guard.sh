grep -qw opt01.synthetic=1 /proc/cmdline
test -f /mnt/guest.sh && test -r /proc/opt02_pipe
limit=/proc/sys/fs/pipe-max-size
saved=$(cat "$limit")
test "$saved" -ge 262144
for n in 65536 "$saved"; do
    echo "$n" >"$limit"
    echo "LIMIT $(cat "$limit")"
    mark
    ./guard
    mark
done
test "$(cat "$limit")" = "$saved"
