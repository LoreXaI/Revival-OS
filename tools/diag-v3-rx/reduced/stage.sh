#!/bin/bash
# New scratch only. Recreate both archived source bases from the pinned tarball.
set -euo pipefail
umask 077
here=$(dirname "$(realpath -e "$0")")
. "$here/../env.sh"
root="$N/$1"
archive="$R/out/kernel-sources/linux-6.12.119.tar.xz"
if [[ $1 = guest ]]; then
    mkdir "$root" "$root/src"
    echo "143b287965acb9e270095b95894e59e2eba306d7e1f6b260d4ba74fca70c0333  $archive" | sha256sum -c -
    tar -xJf "$archive" --strip-components=1 -C "$root/src"
    cd "$root/src"
    for p in "$R"/buildroot/board/ts419/patches/linux/000[89]-*.patch; do
        patch --batch --fuzz=0 -p1 < "$p"
    done
    cp "$L/sim-08/config-arm926" .config
    scripts/config -m MD_RAID1 --disable LOCALVERSION_AUTO --set-str LOCALVERSION "-opt01"
    scripts/config -m NFS_FS -m NFS_V3 -m NFSD -d NFSD_V3_ACL -m RPCSEC_GSS_KRB5
    make -s olddefconfig
    echo '50f26a7e27e617bc6f9913e99f226516609c309c1306256485e9d561942123c0  .config'|sha256sum -c -
elif [[ $1 = target || $1 = replica ]]; then
    recipe="$R/kernel/candidate-191/build.sh"
    echo "eb8e19d6ea5b954fbc3770688619ae40a2b1a71084ac1ae8f42ff534d14fe856  $recipe" | sha256sum -c -
    bash -c "$(sed '/^opt=(/,$d' "$recipe")" "$recipe" "$archive" "$CFG" "$root" trial
    cmp "$CFG" "$root/obj/.config"
else
    exit 2
fi
cd "$root/src"
sim="$K/tools/kirkwood-sim/asym01"
for p in "$sim"/rxcopy/guest/RX-{ALIGN,PAGE}.patch "$sim"/convergence/nfs/RX-MISS.patch; do
    patch --fuzz=0 -s --batch --forward -p1 < "$p"
done
python3 -B "$here/apply.py" "$root/src"
