#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
ev=../../../wiki/docs/testing/evidence/opt02phy/v1
sha256sum --quiet -c FREEZE.sha256
(cd "$ev"; sha256sum --quiet -c SHA256SUMS.txt)
(cd media; sha256sum --quiet -c --ignore-missing SHA256SUMS)
(cd nfs; sha256sum --quiet -c SHA256SUMS; python3 -B test_native512.py)
(cd nfs-review
 sha256sum --quiet -c SHA256SUMS
 python3 -B -m unittest test_review
 python3 -B prior.py ../nfs/records.json | cmp - "../$ev/prior.json"
 python3 -B overlap.py | cmp - "../$ev/overlap.json")
python3 -B ram/check.py
cmp ram/sample.json "$ev/ram.json"
python3 -B reducer.py
python3 -B contrast.py
python3 -B test_gaps.py
python3 -B gaps.py "$ev/http.json" | cmp - "$ev/observer.json"
python3 -B ../hw-tx-01/layout.py | cmp - "$ev/layout.json"
python3 -B ../hw-tx-01/qmap.py | cmp - "$ev/qmap.json"
