#!/bin/bash
# New, private trees only. No installation, DTB or wrapper targets.
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
repo=$(git -C "$here" rev-parse --show-toplevel)
archive=$(realpath -e "${1:?linux-6.12.119.tar.xz}")
out=$(realpath -m "${2:?new absolute directory}")
config="$here/lcd.config"
src="$out/linux"
test "$(sha256sum < "$archive" | cut -d' ' -f1)" = 143b287965acb9e270095b95894e59e2eba306d7e1f6b260d4ba74fca70c0333
test "$(sha256sum < "$config" | cut -d' ' -f1)" = e6f1dd0846f208efe38330dc95c6bc0ce3b46c450e68a847b108ae424d547d06
python3 - "$repo" "$here" <<'PY'
import hashlib, json, sys
from pathlib import Path
repo, here = map(Path, sys.argv[1:])
inv = json.loads((here / "inventory/inventory.json").read_text())
items = sorted((x for x in inv["catalog"] if x["series_index"]), key=lambda x:x["series_index"])
order = (repo / "kernel/patches/6.12/series").read_text().splitlines()
if len(order) != 9 or order != [x["file"] for x in items]:
    raise SystemExit("board series mismatch")
for item in items:
    if hashlib.sha256((repo / item["file"]).read_bytes()).hexdigest() != item["sha256"]:
        raise SystemExit(item["file"])
PY
mkdir "$out"
mkdir "$src"
tar -xJf "$archive" --strip-components=1 -C "$src"
cp "$src/drivers/net/ethernet/marvell/mv643xx_eth.c" "$out/r4.c"
while read -r p; do
    test -f "$repo/$p"
    patch --fuzz=0 --forward --batch -s -d "$src" -p1 < "$repo/$p"
done < "$repo/kernel/patches/6.12/series"
cmp "$src/drivers/net/ethernet/marvell/mv643xx_eth.c" "$out/r4.c"
echo "4342e279b6d1f2013d977bc9ff2423d9b1600cd8eba54c89fd0b28040e28737b  $out/r4.c" | sha256sum -c
source "$here/env.sh"
for mode in lcd netpoll; do
    build="$out/$mode"
    mkdir "$build"
    cp "$config" "$build/.config"
    if ! command -v flex >/dev/null || ! command -v bison >/dev/null; then
        # Fallback to generated Kconfig and DTC sources from the same trusted build.
        donor=${GENERATED_FROM:?provide matching lab directory with source and build}
        for sub in scripts/dtc scripts/kconfig; do
            mkdir -p "$build/$sub"
            for input in "$src/$sub/"*.{l,y}; do cmp "$input" "$donor/source/$sub/${input##*/}"; done
            cp "$donor/build/$sub/"*{lex.c,tab.[ch]} "$build/$sub/"
            for f in "$donor/build/$sub"/.*{lex.c,tab.h}.cmd; do
                sed "s|$donor/source|$src|g" "$f" > "$build/$sub/$(basename "$f")"
            done
        done
    fi
    if [[ $mode == netpoll ]]; then "$src/scripts/config" --file "$build/.config" -e NETCONSOLE; fi
    make -s -C "$src" O="$build" olddefconfig
    if [[ $mode == lcd ]]; then cmp "$config" "$build/.config"; else grep -qx CONFIG_NETPOLL=y "$build/.config"; fi
done
python3 -B "$here/series.py" "$out/r4.c" "$out/profiles"
touch "$out/prepared"
