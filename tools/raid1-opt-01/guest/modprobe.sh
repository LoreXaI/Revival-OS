# Empty tmpfs hides any pre-existing tree of the synthetic root.
mount -t tmpfs tmpfs /lib/modules
base=/lib/modules/$(uname -r)
mkdir -p "$base/kernel/drivers/md"
: > "$base/modules.dep"
if modprobe raid1; then exit 15; fi
test ! -d /sys/module/raid1
echo NEGATIVE-MISSING
cp raid1.ko "$base/kernel/drivers/md/"
echo 'kernel/drivers/md/raid1.ko:' > "$base/modules.dep"
(cd "$base/kernel/drivers/md" && sha256sum -c /mnt/expected)
modprobe raid1
echo MODPROBE-LOADED
