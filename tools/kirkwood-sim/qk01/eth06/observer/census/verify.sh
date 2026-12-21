#!/bin/sh
# Execute only fixture binaries. Store derived objects under a temporary root.
set -eu
umask 077
export LC_ALL=C PYTHONDONTWRITEBYTECODE=1
unset CFLAGS CPPFLAGS LDFLAGS
: "${ARM_CC:?cross compiler}" "${QEMU:?qemu-arm}"
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
export TMPDIR="$tmp"
CC=cc sh build.sh fixture "$tmp/host"
CC="$ARM_CC" LDFLAGS='-s -static' sh build.sh fixture "$tmp/arm"
CC="$ARM_CC" LDFLAGS='-s -static' sh build.sh device "$tmp/device"
if grep -aFq CENSUS_PROC "$tmp/device"; then exit 1; fi
CC=cc LDFLAGS='faults.c -Wl,--wrap=readlinkat' sh build.sh fixture "$tmp/change-host"
CC="$ARM_CC" LDFLAGS='-s -static faults.c -Wl,--wrap=readlinkat' sh build.sh fixture "$tmp/change-arm"
for test in test limits; do
    python3 -B "$test.py" "$tmp/host" > "$tmp/$test-host.json"
    python3 -B "$test.py" "$QEMU" -cpu arm926 "$tmp/arm" > "$tmp/$test-arm.json"
done
python3 -B faults.py "$tmp/change-host" > "$tmp/faults.json"
python3 -B faults.py "$QEMU" -cpu arm926 "$tmp/change-arm" > "$tmp/arm-faults.json"
cmp "$tmp/faults.json" "$tmp/arm-faults.json"
CC=cc python3 -B test_worker.py ../fd > "$tmp/worker.json"
CC=cc CFLAGS="-O2" python3 -B test_worker.py ../fd > "$tmp/optimized.json"
cmp "$tmp/worker.json" "$tmp/optimized.json"
python3 -B - "$tmp" <<'PY'
from pathlib import Path
import json, sys, hashlib
root = Path(sys.argv[1])
def read(name):
    return json.loads((root/(name+'.json')).read_bytes())
def common(name):
    def result(platform):
        x = read(name+'-'+platform)
        x.pop("binary_sha256")
        return x
    a = result("host")
    if a != result("arm"):
        raise ValueError(name)
    return a
print(json.dumps(dict(listener=common('test'), bounds=common('limits'),
                      worker_host=read('worker'), transitions=read('faults'),
                      compiled_device_sha256=hashlib.sha256((root/'device').read_bytes()).hexdigest(),
                      device_executed=False, fit_allowed=False), indent=2, sort_keys=True))
PY
