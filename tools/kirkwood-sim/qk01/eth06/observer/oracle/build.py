"""Generate two closed, synthetic shell oracles from signed-off local sources."""
import hashlib
from pathlib import Path
import runpy
import sys
import re

def pin(path, expected):
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError('input digest mismatch')
    return path

adapter,quiet,storage = map(Path,sys.argv[1:])
# Original repository locations required by the read-only, pinned AST loader.
api=runpy.run_path(str(pin(adapter,'8d54faca857cd6a718408980e8f6accf5f867941bab9401d4bf8983900fc1876')))
header=runpy.run_path(str(pin(quiet,'8d8d622eb4817c6225cfb1554335d76804c3d0a7d3f78743ae3e9b45262309ed')))['HEADER']
gate=pin(storage,'bfaabcb60e95c4ea61991155e88d273bf75a08306506f2fa0cfeb6613d639150').read_text()
raw=header + api['fixture']()['health']
def local(s):
    return re.sub(r'/(?:proc|sys|run|var|usr)/',lambda m:'./mock'+m[0],s)
# Avoid a second rewrite on /proc/sys/ and keep absolute strings in mount grep as data.
Path('gate.sh').write_text(local(gate))
prefix="""export LC_ALL=C
test -d ./mock || exit 1
mock_ready() { test "$1" = ready && grep -qx ready ./mock/run/thermal; }
mock_pidof() {
    case "$1" in smbd|revival-lab-smb) cat "./mock/run/$1";; *) return 1;; esac
}
"""
for label,source in [('cat',raw),('read',api['adapt'](raw,'health'))]:
    for ref,change,count in (
        ('/proc/$$/stat','/proc/407/stat',1),('"$$"','"407"',1),
        ('. /usr/lib/revival/storage-protection.sh','. ./gate.sh',1),
        ('/usr/sbin/revival-thermal ready','mock_ready ready',1),
        ('$(pidof ','$(mock_pidof ',2),
        ('f'*64,hashlib.sha256(b'fixture\n').hexdigest(),1)):
        if source.count(ref)!=count: raise ValueError('contract drift')
        source=source.replace(ref,change)
    source=local(source)
    if re.search(r'(?<!\./mock)/(proc|sys|run|var|usr)/',source.replace('/proc/sys/', '/proc/')) or '$$' in source:
        raise ValueError('unexpected path')
    Path('health-'+label+'.sh').write_text(prefix+source)
