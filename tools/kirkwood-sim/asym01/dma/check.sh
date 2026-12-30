#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
(cd "$here" && sha256sum -c SHA256SUMS)
python3 -B "$here/dma.py" "$@" | cmp - "$here/expected.json"
echo 'H3 DMA model PASS'
