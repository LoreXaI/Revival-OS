for d in sdb sdc sdd sde; do
    test -b /dev/${d}3
    echo 1 > /sys/block/$d/queue/rotational
    grep -qx 1 /sys/block/$d/queue/rotational
    echo ROT "$d" "$(cat /sys/block/$d/queue/rotational)"
done
