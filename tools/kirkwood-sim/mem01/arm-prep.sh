#!/bin/bash
# Keep the donor tree and its Kbuild outputs read-only. Only O= trees are built.
set -euo pipefail
dst=${1:?new absolute directory}
src=${2:?source without generated files}
build=${3:?LCD build}
config=${4:?Kconfig for marvell}
mkdir "$dst"
cmd="$build/drivers/net/ethernet/marvell/.mv643xx_eth.o.cmd"
cc=$(awk 'NR==1 {print $3}' "$cmd")
export CROSS_COMPILE=${cc%gcc}
export ARCH=arm
echo "$CROSS_COMPILE" > "$dst/cross"
echo "e6f1dd0846f208efe38330dc95c6bc0ce3b46c450e68a847b108ae424d547d06  $build/.config" | sha256sum -c
# Private directory hierarchy with immutable dependencies linked to original paths.
python3 -B - "$src" "$dst/tree" "$config" <<'PY'
from pathlib import Path
import sys,shutil
src,out,config=map(Path,sys.argv[1:])
def overlay(s,d,chain):
    d.mkdir()
    for entry in s.iterdir():
        if entry.name=='.git':
            continue
        p=d/entry.name
        if chain and entry.name==chain[0]:
            overlay(entry,p,chain[1:])
        elif not chain and entry.name=='Kconfig':
            shutil.copyfile(config,p)
        else:
            p.symlink_to(entry.resolve())
overlay(src,out,['drivers','net','ethernet','marvell'])
PY
for mode in lcd netpoll; do
    obj="$dst/$mode"
    mkdir "$obj"
    cp "$build/.config" "$obj/.config"
    if ! command -v flex >/dev/null || ! command -v bison >/dev/null; then
        # The lab build already contains generated sources for these exact inputs.
        for sub in scripts/dtc scripts/kconfig; do
            mkdir -p "$obj/$sub"
            cp "$build/$sub/"*{lex.c,tab.[ch]} "$obj/$sub/"
            for f in "$build/$sub"/.*{lex.c,tab.h}.cmd; do
                sed "s|$src|$dst/tree|g" "$f" > "$obj/$sub/$(basename "$f")"
            done
        done
    fi
    if [[ $mode == netpoll ]]; then "$src/scripts/config" --file "$obj/.config" -e NETCONSOLE; fi
    make -s -C "$dst/tree" O="$obj" olddefconfig
    grep -qx 'CONFIG_PAGE_POOL=y' "$obj/.config"
    if [[ $mode == netpoll ]]; then grep -qx 'CONFIG_NETPOLL=y' "$obj/.config"; fi
    make -s -j4 -C "$dst/tree" O="$obj" net/core/page_pool.o drivers/net/ethernet/marvell/mv643xx_eth.o
done
