#!/bin/bash
set -euo pipefail
umask 077
here="$PWD"
mkdir "$F25_DIR/constant"
cd "$F25_DIR/constant"
cp "$here"/{init,cpio.list,boot.sh} .
sed -e 's/if (cap==4096) sleep(2);//' \
    -e 's/trial(4096,0); trial(16384,1); trial(32768,0); trial(65536,1);/sleep(2); for (unsigned i=0;i<6;i++) trial(32768,0);/' "$here/check.c" >check.c
grep -q 'i<6;i++) trial(32768,0)' check.c
bash boot.sh "$@"
