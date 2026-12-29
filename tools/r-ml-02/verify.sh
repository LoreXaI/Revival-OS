#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
E=$(realpath ../../wiki/docs/testing/evidence/r-ml-02/v1)
work=$(mktemp -d)
trap 'find "$work" -maxdepth 1 -type f -delete; rmdir "$work"' EXIT
(cd "$E";sha256sum --quiet -c SHA256SUMS.txt)
cp "$E"/{samples,gate,replay,trace}.json "$E/pause-samples.json.gz" "$work/"
cp "$E"/{ram-samples.json,queue-samples.json.gz} "$work/"
for tool in control evaluate rank timeline latency queues;do python3 -B "$tool.py" "$work";done
for name in controls results ranking paced windows latency queues ram;do cmp "$E/$name.json" "$work/$name.json";done
python3 -B bus.py "$E/bus.json" | cmp - "$E/bus.json"
python3 -B recovery/reads.py "$E" | cmp - "$E/read-recovery.json"
python3 -B tails/sliding.py "$E" | cmp - "$E/sliding.json"
python3 -B tails/inspect_tails.py "$E" | cmp - "$E/tails.json"
python3 -B safety/report.py "$E" | cmp - "$E/safety.json"
python3 -B safety/negative.py "$E"
python3 -B -m unittest discover -s tails
(cd mixed;python3 -B report.py "$E/mixed_samples.json" | cmp - "$E/mixed.json"
 MIXED_SAMPLES="$E/mixed_samples.json" python3 -B -m unittest test_mixed)
(cd arm;sha256sum --quiet -c SHA256SUMS.txt;python3 -B -m unittest test_ram2
 for f in build.json verify.json asm.txt;do cmp "$f" "$E/arm-$f";done)
python3 -B -m unittest test_transfer
