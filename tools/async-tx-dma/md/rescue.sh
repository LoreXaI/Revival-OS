#!/bin/bash
# Independent regression of unmodified r3 -> r4 -> r3 over temporary images.
set -euo pipefail
umask 077
export PYTHONDONTWRITEBYTECODE=1
unset PYTHONOPTIMIZE
lab=$(realpath "${1:?lab out/}")
out=$(realpath "${2:?build workdir}")
repo=$(cd "$(dirname "$0")"/../../.. && pwd)
kit=$lab/rc25-raid-public-kit.3kYbdZ
runner=$repo/buildroot/full-system/test-usb-release-rescue-qemu.py
delta=$repo/tools/async-tx-dma/md/rescue-r4.patch
test "$(df -Pk "$out" | awk 'END{print $4}')" -ge 7340032
mkdir "$out/rescue"
cd "$out/rescue"
export TMPDIR="$PWD"
# Keep the originals and firmware branch out of the installation path.
cp "$lab/1.91-rc1-r3.zwbXAu/candidate.ext4" incumbent.ext4
cp "$lab/r4-root-md/candidate.ext4" candidate.ext4
cat >SHA256SUMS <<'EOF'
413d575b91b29f64b27ed91e7b89fe8dea033c3cdaa856d5dc831cda0cc590e6  incumbent.ext4
65c00ffdad2cb00efa58563571c1eae24d9935d3dbcceafa3640c78368f345fc  candidate.ext4
EOF
trap 'rm -f -- incumbent.ext4 candidate.ext4 apps swupdate usb-release-update.py test-release-qemu.py' EXIT
sha256sum -c SHA256SUMS
common=(
    --qemu "$lab/legacy-compat/out/revival-smb-state-final.aoC5wNtE/qemu-system-arm" \
    --kernel "$lab/update-tests/qemu/arch/arm/boot/zImage" \
    --dtb "$lab/legacy-compat/out/phase5-services-qemu/versatile-pb.dtb" \
    --gen-init-cpio "$kit/lab-device/gen_init_cpio" --busybox "$kit/current/rescue/busybox/busybox" \
    --runtime "$lab/update-tests/runtime" --kernel-release 6.12.119 \
    --installed-root "$kit/root-extracted" --tool "$lab/update-tests/runtime/usb-release-rescue.arm" \
    --incumbent-image "$PWD/incumbent.ext4" --candidate-image "$PWD/candidate.ext4"
)
# Check the unmodified installer first. SWUpdate prepare on the existing
# read-only r3 filesystem needs its real state path and ephemeral fixture keys.
python3 -B "$runner" "${common[@]}" --log "$PWD/stock.log" | tee stock-verdict.log
grep -q '^PASS exact release images installed and rolled back' stock-verdict.log
patch --batch --fuzz=0 -o rescue-r4.py "$runner" <"$delta"
for path in apps swupdate usb-release-update.py test-release-qemu.py; do
    ln -s "$(dirname "$runner")/$path" "$path"
done
python3 -B rescue-r4.py "${common[@]}" --swupdate-runtime "$kit/swu-arm" --log "$PWD/console.log" | tee verdict.log
grep -q '^PASS exact release images installed and rolled back' verdict.log
grep -q '^PASS SWUpdate prepare and authenticated Samba format' verdict.log
sha256sum -c SHA256SUMS
sha256sum "$runner" "$delta" rescue-r4.py "$lab/update-tests/qemu/arch/arm/boot/zImage" "$lab/update-tests/runtime/usb-release-rescue.arm" console.log verdict.log stock.log stock-verdict.log |
    awk '{n=split($2,p,"/");print $1"  "p[n]}' >inputs.sha256
