#!/bin/sh
set -eu
umask 077
kind=$1
dest=$2
shift 2
kit="$TMPDIR/${dest##*/}"
test ! -e "$dest" && test ! -e "$dest.log" || exit 1
python3 -B verify_ra_inputs.py "$@"
python3 -B prepare.py "$kind" "$kit"
python3 -B "$kit/guest.py" "$@" "$dest" >"$dest.log" 2>&1
mkdir "$dest/kit"
cp "$kit/fixture.c" "$kit/guest.sh" "$kit/guest.py" "$dest/kit/"
