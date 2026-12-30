#!/bin/sh
set -eu
cd "$(dirname "$0")"
ev=../../../wiki/docs/testing/evidence
sh flows/check.sh
sh rx/check.sh
sh dma/check.sh "$ev/eth06"
sh txdma/check.sh "$@"
sh map2/check.sh "$@"
python3 -B copybreak/test.py | cmp - copybreak/expected.json
python3 -B rxsync/test.py "$@" | cmp - rxsync/expected.json
python3 -B ../hw-tx-01/layout.py | cmp - "$ev/opt02phy/v1/layout.json"
python3 -B study.py | cmp - "$ev/asym01/v1/model.json"
python3 -B budget.py | cmp - "$ev/asym01/v1/budget.json"
echo 'ASYM-01 PASS'
