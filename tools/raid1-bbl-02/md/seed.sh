# Fragment only for the synthetic ARM926 guest.
grep -qw opt01.synthetic=1 /proc/cmdline || exit 99
set -x
mdadm --create "$dev" --run --level=1 --metadata=1.0 --raid-devices=2 --bitmap=none --size=65400 $parts
wait_done
cat /proc/mdstat
cat "$md/component_size"
mkfs.ext4 -q -b 4096 -E lazy_itable_init=0,lazy_journal_init=0 "$dev"
mount -o noatime "$dev" "$data"
cp payload "$data/payload"
sync
(cd "$data" && sha256sum -c /mnt/payload.sha)
umount "$data"
mdadm --stop "$dev"
mdadm --assemble --readonly --update=no-bbl "$dev" $parts
mdadm --detail "$dev"
mdadm --stop "$dev"
for d in $parts; do mdadm --examine "$d"; done
