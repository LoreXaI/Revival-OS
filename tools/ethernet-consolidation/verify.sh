#!/bin/bash
# Host-only regression suite. No downloads or changes to the kernel tree.
set -euo pipefail
export LC_ALL=C PYTHONDONTWRITEBYTECODE=1

root=$(realpath -e "${1:?prepared directory}")
tip=$(realpath -e "${2:?pinned mainline mv643xx_eth.c}")
cd "$(dirname "$0")"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
repo=$(git rev-parse --show-toplevel)
eth=389ded37b221669903200be7f369efce8482325c
tools=docs/evidence/v1.91-rc1/tools/ethernet
cmp "$root/linux/drivers/net/ethernet/marvell/mv643xx_eth.c" "$root/r4.c"
python3 inventory/audit.py --repo "$repo"
python3 review/audit.py
python3 series.py "$root/r4.c" "$work/profiles"
python3 lab/derive.py "$work/profiles"
python3 guards/check.py "$work/profiles/R0.c" "$work/profiles/mem" > "$work/guards.json"
cmp guards/host.json "$work/guards.json"
python3 upstream/replay.py "$root/r4.c" "$tip" "$work/profiles/mem" "$work/net" > "$work/up.json"
cmp upstream/host.json "$work/up.json"
git -C "$repo" archive "$eth" "$tools/c1" "$tools/c2" "$tools/check-c2-refill.py" \
    "$tools/irq-lifecycle" kernel/patches/6.12/ethernet/experiments | tar -xf - -C "$work"
python3 "$work/$tools/c2/check.py" "$root/linux" > "$work/c2.txt"
cmp c2.txt "$work/c2.txt"
echo "OK: history, profiles, reverse, histogram, ASan/UBSan, upstream, Orion/C2"
