#!/bin/sh
set -eu
export LC_ALL=C
umask 022

if [ "$#" -ne 2 ]; then
    printf 'Usage: %s NEW_WORK_DIRECTORY BUILDROOT_2025_02_20\n' "$0" >&2
    exit 2
fi

script=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
source_tree=$(realpath -e -- "$2")
grep -Fxq 'export BR2_VERSION := 2025.02.20' "$source_tree/Makefile"
mkdir -- "$1"
work=$(realpath -e -- "$1")
case "$work/" in "$source_tree/"*) exit 2 ;; esac
mkdir "$work/dl" "$work/patches"
mkdir "$work/patches/minidlna"
install -m 0644 "$script"/engine-patches/*.patch "$work/patches/minidlna"

if [ -d "$source_tree/dl" ]; then
    find "$source_tree/dl" -mindepth 2 -maxdepth 2 -type f ! -name '.lock' |
        while IFS= read -r cached; do
            relative=${cached#"$source_tree/dl/"}
            mkdir -p -- "$work/dl/${relative%/*}"
            ln -s -- "$cached" "$work/dl/$relative"
        done
fi

# Use Buildroot's checked primary/fallback mirrors for ReadyMedia.
cfg=$work/minimal.config
cat "$script/engine-armv5.config" >"$cfg"
printf 'BR2_GLOBAL_PATCH_DIR="%s/patches"\n' "$work" >>"$cfg"
jobs=$(nproc)
if [ "$jobs" -gt 8 ]; then jobs=8; fi
make -C "$source_tree" O="$work/output" BR2_DEFCONFIG="$cfg" defconfig
make -C "$source_tree" O="$work/output" BR2_DL_DIR="$work/dl" -j"$jobs" minidlna host-patchelf >"$work/build.log" 2>&1 || {
    tail -60 "$work/build.log" >&2
    exit 1
}
"$script/stage-engine.py" "$work/output" "$work/payload"
printf 'Revival Media ARMv5 payload in %s/payload\n' "$work"
