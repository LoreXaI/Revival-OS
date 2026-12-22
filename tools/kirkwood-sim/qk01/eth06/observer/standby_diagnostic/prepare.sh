#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
set -eu
[ "$#" -eq 2 ] || { echo "usage: $0 STORAGE_PROTECTION_SH NEW_DIRECTORY" >&2; exit 2; }
src=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
sh "$src/../standby/prepare.sh" "$1" "$2"
cd "$2"
patch --batch --forward --fuzz=0 -p1 < "$src/storage.patch"
cp "$src/veto.h" "$src/veto.inc" health/
sha256sum --quiet -c "$src/profile.sha256"
