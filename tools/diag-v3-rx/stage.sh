#!/bin/bash
set -euo pipefail
umask 077
orig=$(realpath -e "$1")
sim=$(realpath -e "$2")/tools/kirkwood-sim/asym01
root=$(realpath -m "$3")
mkdir "$root"
cd "$root"
echo "e6413c73265e1d2c8719741c57081f0b6b369c203876f77c73c8f7d80db7286d  $orig/obj/vmlinux"|sha256sum -c -
cp -a "$(realpath -e "$orig/src")" src
for p in "$sim"/rxcopy/guest/RX-{ALIGN,PAGE}.patch "$sim"/convergence/nfs/RX-MISS.patch; do
    patch --fuzz=0 -s --batch --forward -p1 -d src < "$p"
done
cp -a "$orig/obj" obj
python3 - "$orig" "$root" <<'PY'
import os,sys,pathlib
a,b=sys.argv[1:]
for f in pathlib.Path('obj').rglob('*'):
    if f.is_symlink():
        name=os.readlink(f)
        if name.startswith('/'):
            assert name.startswith(a+'/'),name
            f.unlink()
            f.symlink_to(name.replace(a,b))
    elif f.name.endswith('.cmd') or f.name=='Makefile':
        raw=f.read_bytes()
        if a.encode() in raw:
            st=f.stat()
            f.write_bytes(raw.replace(a.encode(),b.encode()))
            os.utime(f,ns=(st.st_atime_ns,st.st_mtime_ns))
assert pathlib.Path('obj/source').resolve()==pathlib.Path(b)/'src'
PY
