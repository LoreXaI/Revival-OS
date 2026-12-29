#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
set -eu
here=$PWD
mkdir "$OUT"
cd "$OUT"
export TMPDIR=$PWD
python3 -B "$here"/stream.py "$UPNP"
diff -u --label a/upnphttp.c --label b/upnphttp.c "$UPNP" upnphttp.exp.c >MC13.patch || test $? = 1
"${B}gcc" -O2 -Wall -Wextra -Werror -I. -static "$here/stream.c" -o stream.arm
"$Q" -cpu arm926 ./stream.arm >stream.txt
cat stream.txt
