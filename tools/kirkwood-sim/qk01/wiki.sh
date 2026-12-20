#!/bin/bash
# Build the branch wiki and check that evidence is readable from the generated pages.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
wiki="$here/../../../wiki"
out=$(realpath -m "${1:?new directory}")
mkdir "$out"
for config in mkdocs mkdocs-offline; do
    site="$out/$config"
    "${PYTHON:-python3}" -B -m mkdocs build --strict -f "$wiki/$config.yml" -d "$site"
    for lot in v1 rc8 net-v1 core-v1 dma-v1 bus-v1 mem-v1; do
        "${PYTHON:-python3}" -B "$wiki/verify-evidence.py" "$site" qk01 "$lot"
    done
done
