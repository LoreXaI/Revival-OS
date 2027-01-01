#!/bin/sh
# Copy the paired build, leave original and stock comparison intact.
set -eu
umask 077
here=$(dirname "$(realpath "$0")")
mkdir "$2"
cp -a "$1"/smartmontools-7.4 "$1"/builtin "$2"/
cd "$2"
echo 'c0afeb70783dec94d7c0bb130fe79bdca1316cf871366d7a2463a65bfdc758a8  smartmontools-7.4/drivedb.h' | sha256sum -c -
{
    echo '#define DB_PIN "c0afeb70783dec94d7c0bb130fe79bdca1316cf871366d7a2463a65bfdc758a8"'
    cat "$here/adaptive.inc"
} >smartmontools-7.4/adaptive.inc
sed -i '/^int showmatchingpresets(/ {n;a\
  if (getenv("LAB_TABLE")) return regenerate(model,firmware);
}
 /^int showallpresets()/i #include "adaptive.inc"
s/ = lookup_drive(model, firmware, \&dbversion);/ = adaptive_lookup(model, firmware, dbversion);/' smartmontools-7.4/knowndrives.cpp
grep -q ' = adaptive_lookup(' smartmontools-7.4/knowndrives.cpp
export LC_ALL=C SOURCE_DATE_EPOCH=1700000000
make -C builtin smartctl >log 2>&1 || { tail -16 log; exit 1; }
"${CC%gcc}strip" --strip-unneeded builtin/smartctl -o adaptive
sha256sum adaptive
stat -c '%s' adaptive
