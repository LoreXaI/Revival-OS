#!/bin/bash
# Derive two test-only ARM926 kernels from one independent copy.
set -euo pipefail
umask 077
here=$(dirname "$(realpath -e "$0")")
export J=$(realpath -e "$TMPDIR")
[[ "$J" = /dev/shm/rx-ext42.* && $(stat -c %a "$J") = 700 ]]
[[ -z "${KBUILD_OUTPUT:-}" && ! -e "$J/STOP" ]]
fault="$R/out/worktrees/kirkwood-sim/tools/kirkwood-sim/asym01/convergence/nfs/guest-fault.patch"
echo "89f10ebc60e3b46bf7f9f5c5df56f8aafa4bcb5b6d81d893defcd0e5cd03bb7c  $fault" | sha256sum -c
cd "$J/twins"
[[ "$PWD" = "$J/twins" && -d src && ! -L src ]]
[[ -z "$(find src -type l -lname '/*' -print -quit)" ]]
base="$J/reference"
cmp "$base/native" src/arch/arm/boot/zImage
sha256sum src/fs/ext4/inode.c src/mm/filemap.c src/.config > baseline.sha256
for name in enospc eio; do
    [[ ! -e "$J/STOP" ]]
    mkdir "$J/$name"
    patchfile=$fault
    [[ "$name" = enospc ]] || patchfile="$here/eio.patch"
    sha256sum -c baseline.sha256
    sha256sum "$patchfile"
    patch -p1 --batch --forward --fuzz=0 -d src < "$patchfile"
    sha256sum src/fs/ext4/inode.c src/mm/filemap.c
    bash "$here/../build.sh" "$PWD" guest
    cmp src/.config "$base/.config"
    if cmp -s native "$base/native"; then exit 1; fi
    for module in *.ko; do cmp "$module" "$base/$module"; done
    cp native notes *.ko "$J/$name/"
    sha256sum "$J/$name"/*
    patch -p1 --batch --reverse --fuzz=0 -d src < "$patchfile"
    sha256sum -c baseline.sha256
    du -sk "$J"
done
