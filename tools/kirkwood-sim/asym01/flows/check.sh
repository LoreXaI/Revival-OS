#!/bin/sh
set -eu
cd "$(dirname "$0")"
sha256sum -c SHA256SUMS
python3 -B test_flows.py
python3 -B flows.py "$@" | cmp replay.json -
