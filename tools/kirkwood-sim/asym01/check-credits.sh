#!/bin/sh
set -eu
cd "$(dirname "$0")"
ev=../../../wiki/docs/testing/evidence
python3 -B budget.py | cmp - "$ev/asym01/v1/budget.json"
python3 -B credits.py | cmp - "$ev/asym01-crediti/v1/credits.json"
python3 -B reserve.py | cmp - "$ev/asym01-crediti/v1/reserve.json"
if [ "$#" = 1 ]; then
    python3 -B extract_polls.py "$1" | cmp - "$ev/asym01-crediti/v1/polls.json"
fi
(cd "$ev/asym01-crediti/v1" && sha256sum -c SHA256SUMS.txt)
