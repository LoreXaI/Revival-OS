#!/bin/sh
# Run on the PC. Expose only the sample and read-only UI inside the sandbox.
set -eu
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
state=$(realpath -e -- "${1:?usage: serve-revival.sh PRIVATE_STATE_DIRECTORY [PORT]}")
port=${2:-8766}
test -d "$state" && test -O "$state" && test "$(stat -c %a -- "$state")" = 700
test -s "$state/latest.json" && test ! -L "$state/latest.json"
if [ -n "$(find "$state" -mindepth 1 -maxdepth 1 ! -name latest.json ! -name '.latest.??????' -print -quit)" ]; then
    printf '%s\n' 'Use a directory dedicated to the telemetry snapshot.' >&2
    exit 1
fi
exec bwrap --die-with-parent --new-session --unshare-all --unshare-user \
    --share-net --disable-userns --cap-drop ALL --clearenv --setenv PATH /usr/bin:/bin \
    --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib64 /lib64 \
    --proc /proc --dev /dev --tmpfs /tmp --dir /app/phase4 --dir /app/static \
    --ro-bind "$here/viewer.py" /app/phase4/viewer.py \
    --ro-bind "$here/dashboard_assets.py" /app/phase4/dashboard_assets.py \
    --ro-bind "$here/dashboard-assets.js" /app/phase4/dashboard-assets.js \
    --ro-bind "$here/observer.html" /app/phase4/observer.html \
    --ro-bind "$here/observer.js" /app/phase4/observer.js \
    --ro-bind "$here/diagnostic-report.js" /app/phase4/diagnostic-report.js \
    --ro-bind "$here/storage-smart.js" /app/phase4/storage-smart.js \
    --ro-bind "$here/storage-identify.js" /app/phase4/storage-identify.js \
    --ro-bind "$here/view-storage-maintenance.js" /app/phase4/view-storage-maintenance.js \
    --ro-bind "$here/view-storage-recovery.js" /app/phase4/view-storage-recovery.js \
    --ro-bind "$here/settings.css" /app/phase4/settings.css \
    --ro-bind "$here/storage.css" /app/phase4/storage.css \
    --ro-bind "$here/../static/style.css" /app/static/style.css \
    --ro-bind "$state" /snapshot \
    /usr/bin/python3 /app/phase4/viewer.py --snapshot /snapshot/latest.json --port "$port"
