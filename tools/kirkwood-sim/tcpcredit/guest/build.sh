#!/bin/bash
# New, private, disposable guest. No changes to H3 images.
set -eo pipefail
umask 077
here=$(dirname "$(realpath "$0")")
. "$R/out/lab-results/hr-softirq-01/a/env"
export TMPDIR="$G" KBUILD_BUILD_TIMESTAMP='2026-11-29 00:00:00 UTC' KBUILD_BUILD_HOST=build
unset M
dir="$G/src"; case $1 in hr|hrtx) dir="$G/src-hr";; esac
case $1 in
base|hr)
  mkdir "$dir"
  cd "$dir"
  src="$R/out/kernel-sources/linux-6.12.119.tar.xz"
  echo "143b287965acb9e270095b95894e59e2eba306d7e1f6b260d4ba74fca70c0333  $src" | sha256sum -c -
  tar -xJf "$src" --strip-components=1
  for p in "$R"/buildroot/board/ts419/patches/linux/000[89]*patch;do patch -p1 --fuzz=0 < "$p";done
  cp "$L/raid1-read-03/c-b/guest/obj/.config" .config
  make -s olddefconfig
  echo '50f26a7e27e617bc6f9913e99f226516609c309c1306256485e9d561942123c0  .config'|sha256sum -c -
  if [[ $1 = hr ]]; then scripts/config -e HIGH_RES_TIMERS; make -s olddefconfig; grep -Fx CONFIG_HIGH_RES_TIMERS=y .config; fi
  ;;
tx|hrtx)
  cd "$dir"
  python3 -B "$here/pacing.py" "$dir"
  ;;
dual|trace)
  cd "$dir"
  python3 -B "$here/instrument.py" "$dir" "$1"
  ;;
*) exit 2;;
esac
make -s -j4 zImage modules
mkdir "$G/$1"
cp arch/arm/boot/zImage .config "$G/$1/"
find fs net -name '*.ko' -exec cp {} "$G/$1/" \;
sha256sum "$G/$1/"*
