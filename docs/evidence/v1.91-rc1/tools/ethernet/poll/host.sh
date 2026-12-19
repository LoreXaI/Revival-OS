#!/bin/bash
set -euo pipefail
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
d=$(mktemp -d)
trap 'rm -rf -- "$d"' EXIT
export TMPDIR="$d"
src=${1:?missing patched driver source}
sed -n -e '/^#define PORT_STATUS/,/^#define TXQ_CURRENT_DESC_PTR/p' -e '/^#define BUFFER_OWNED_BY_DMA/,/^#define TX_ENABLE_INTERRUPT/p' -e '/^#define DESC_DMA_MAP_PAGE/p' "$src" > "$d/defs.h"
sed -n -e '/^static void txq_maybe_wake/,/^\/\* tx \*/p' -e '/^static void txq_kick/,/^\/\* tx rate control/p' -e '/^static void mv643xx_eth_collect_events/,/^static void port_start(/{ /^static void port_start(/!p; }' "$src" >"$d/tested.h"
sed -n '/^struct mv643xx_poll_stats {/,/^};/p' "$src" > "$d/stats.h"
def=()
if [[ ${TRACE:-0} = 1 ]]; then def+=(-DTRACE=1); fi
if grep -q '^#define MV643XX_REFILL_CREDIT' "$src"; then def+=(-DREFILL=1); fi
if [[ -s "$d/stats.h" && ${DIAG:-1} = 1 ]]; then def+=(-DCONFIG_MV643XX_ETH_POLL_STATS=1); fi
cc "${def[@]}" -std=gnu11 -Wall -Werror -O1 -Wno-unused-but-set-variable -I"$d" -fsanitize=undefined,address -fno-sanitize-recover=all -no-pie "$here/host.c" -o "$d/host"
if [[ ${TRACE:-0} = 1 ]]; then
    timeout 60 "$d/host" | sha256sum
else
    timeout 20 "$d/host"
fi
