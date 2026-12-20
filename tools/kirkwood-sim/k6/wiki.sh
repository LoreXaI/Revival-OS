#!/bin/bash
# Add the experimental page to an ephemeral copy of the frozen navigation.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=${1:?output directory}
mkdir "$out"
cp -R "$here/../../../wiki" "$out/wiki"
cp "$here/kirkwood-k6.md" "$out/wiki/docs/testing/"
sed -i '/testing\/kirkwood-sim.md$/a\      - Kirkwood K6 e crediti C2: testing/kirkwood-k6.md' "$out/wiki/mkdocs.yml"
for config in mkdocs mkdocs-offline; do
    "${PYTHON:-python3}" -B -m mkdocs build --strict -f "$out/wiki/$config.yml" -d "$(realpath "$out")/$config"
    grep -q 'testing/kirkwood-k6' "$out/$config/index.html"
done
