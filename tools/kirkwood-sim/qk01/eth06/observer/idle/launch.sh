#!/bin/bash
set -eu
umask 077
cd "$Q"
mapfile -t qk < <(python3 -B -c 'from pathlib import Path; import inputs, os; p=inputs.check(Path(os.environ["LAB"]))[0]; print(p["qemu"]); print(p["dtb"])')
test "${#qk[@]}" = 2 || exit 1
base=$1
dest=$2
mkdir "$dest"
cp --sparse=always "$base/base.ext4" "$dest/trial.ext4"
cd "$dest"
truncate -s 64M one two state
timeout -k 3 400 "${qk[0]}" -M versatilepb -cpu arm926 -smp 1 -m 256 -display none -monitor none -serial stdio -nic none -netdev hubport,id=internal,hubid=0 -device rtl8139,netdev=internal,romfile= -no-reboot \
 -icount shift="${6:-3}",sleep=off -rtc clock=vm,base=2026-01-01T00:00:00 -kernel "$K/arch/arm/boot/zImage" -dtb "${qk[1]}" \
 -drive file=trial.ext4,if=scsi,format=raw -drive file=one,if=scsi,format=raw -drive file=two,if=scsi,format=raw -drive file=state,if=scsi,format=raw -append "console=ttyAMA0,115200 root=/dev/sda rootwait rw init=/qk-init qk_idle=1 panic=-1 -- $3 $4 $5 ${7:-all}" >console 2>&1
grep -q '^QK_IDLE_DONE' console
debugfs -R 'dump /events events' trial.ext4 2>log
test -s events
rm trial.ext4 one two state
