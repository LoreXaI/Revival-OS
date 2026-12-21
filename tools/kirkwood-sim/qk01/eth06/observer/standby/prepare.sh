#!/bin/sh
# Generate a distinct lab reader in a new directory. No device access.
set -eu
[ "$#" -eq 2 ] || { echo "usage: $0 STORAGE_PROTECTION_SH NEW_DIRECTORY" >&2; exit 2; }
src=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
python3 -B "$src/../functional/prepare.py" "$1" "$2"
cd "$2"
patch --batch --forward --fuzz=0 -p1 < "$src/standby.patch"
sha256sum --quiet -c "$src/profile.sha256"
cp "$src/check_health.py" health/check_health.py
cp "$src/check_irq.py" health/check_irq.py
