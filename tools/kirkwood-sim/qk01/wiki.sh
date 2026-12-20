#!/bin/bash
# Overlay only this page and K6 on an ephemeral copy of the historic wiki.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=$(realpath -m "${1:?new directory}")
mkdir "$out"
cp -R "$here/../../../wiki" "$out/wiki"
cp "$here/../k6/kirkwood-k6.md" "$here/qk01.md" "$out/wiki/docs/testing/"
sed -i '/testing\/kirkwood-sim.md$/a\      - Kirkwood K6 e crediti C2: testing/kirkwood-k6.md\n      - QEMU e Kirkwood QK-01: testing/qk01.md' "$out/wiki/mkdocs.yml"
for config in mkdocs mkdocs-offline; do
    "${PYTHON:-python3}" -B -m mkdocs build --strict -f "$out/wiki/$config.yml" -d "$out/$config"
    grep -q 'testing/qk01' "$out/$config/index.html"
done
