#!/bin/bash
# Reuse the official recovery VM. Keep its historical fixture kernel separate
# from the new three-profile parity matrix.
set -euo pipefail
umask 077
export PYTHONDONTWRITEBYTECODE=1
unset PYTHONOPTIMIZE
lab=$(realpath "${1:?lab out/}")
out=$(realpath -m "${2:?new output}")
mkdir "$out"
cd "$(dirname "$0")"/../../../buildroot/full-system
kit=$lab/rc25-raid-public-kit.3kYbdZ
jansson=$kit/publish/storage-source/inputs
cc=$kit/link/arm-gcc
s=storage-layout
util=$kit/publish/source-rebuild-final/util-linux-2.41.5
prot=storage-protection
"$s/install-storage-layout.sh" "$out/stage" "$cc" "$jansson" "$util"
"$cc" -std=c11 -O2 -Wall -Wextra -Werror "$prot/storage-protection.c" \
    -I"$jansson/include" "$jansson/lib/libjansson.a" -o "$out/protection.arm"
test "$(sha256sum "$TARGET_ROOT" | cut -d' ' -f1)" = "$TARGET_SHA256"
for item in bin/busybox usr/lib/libcrypto.so.3; do
    debugfs -R "dump /$item $out/${item##*/}" "$TARGET_ROOT"
    test -s "$out/${item##*/}"
done
chmod 0755 "$out/busybox"
images=$lab/raid-rejoin-review.sOygEj/images
qemu=$lab/legacy-compat/out/revival-smb-state-final.aoC5wNtE/qemu-system-arm
layout=$out/stage/usr/libexec/revival/storage-layout
args=("$images" --qemu "$qemu" --layout-helper "$layout" --libcrypto "$out/libcrypto.so.3"
      --busybox "$out/busybox" --module-tree "$lab/raid-rejoin-review.sOygEj/kernel"
      --protection-helper "$out/protection.arm")
for item in primary:interrupt raid1-2:thermal-delay; do
    python3 -B "$s/test-raid-boot-qemu.py" "${args[@]}" --profile "${item%:*}" "--${item#*:}" \
        --console "$out/${item#*:}.log" 2>&1 | tee "$out/${item#*:}.verdict"
done
sha256sum "$s/test-raid-boot-qemu.py" "$images"/{rootfs.ext4,zImage,versatile-pb.dtb} \
    "$out"/{busybox,libcrypto.so.3,protection.arm} "$layout" "$out"/*.{log,verdict} | \
    awk '{n=split($2,p,"/");print $1"  "p[n]}' >"$out/inputs.sha256"
