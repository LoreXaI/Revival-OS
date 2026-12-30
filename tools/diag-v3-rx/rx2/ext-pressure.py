"""Generate a private sibling of the ext42 fixture. Use only its synthetic devices."""
from pathlib import Path
import os
import shutil
import subprocess
import sys

if len(sys.argv) not in (3,4) or sys.argv[3:] not in ([],['tight']):
    raise ValueError('label guest [tight]')
here = Path(__file__).resolve().parent
src = here.parent/'ext42'
tmp = Path(os.environ['TMPDIR']).resolve()
if tmp.parent!=Path('/dev/shm') or tmp.stat().st_mode & 0o077:
    raise ValueError('private scratch')
dest = tmp/'source'
dest.mkdir()
for name in ('ext4','guest','rx2'):
    (dest/name).symlink_to(here.parent/name)
target = dest/'ext42'
target.mkdir()
shutil.copyfile(src/'test_guest.py',target/'test_guest.py')


def change(s,a,b):
    if s.count(a)!=1:
        raise ValueError(a)
    return s.replace(a,b)


p = (here/'overlap.inc').read_text()
p = change(p,'NROUND=24','NROUND=12')
p = change(p,'open("in",','open("other",')
p = change(p,'check(pread(input,buf,M,((r*8+m)%32)*M)==M);',
           'check(pread(input,buf,B,0)==B);')
# Extents and filesystem preallocation can affect st_blocks. Verify file size,
# both paths and every byte, then truncate and fsync before sampling again.
p = change(p,'s.st_blocks==8192','s.st_blocks>=8192')
p = change(p,'!ftruncate(l,0) && !fstat','!ftruncate(l,0) && !fsync(l) && !fstat')
p = change(p,'(size_t)(init-20480)*1024','(size_t)(init-28672)*1024')
tight = sys.argv[3:] == ['tight']
if tight:
    p = change(p,'init-28672','init-12288')
    p = change(p,'NROUND=12','NROUND=16')
p = '#define M CHUNK\n#define buf observed\n#define check(x) CHECK(x)\n'+p
probe = change((src/'probe.c').read_text(),'int main(',p+'\nint main(')
probe = change(probe,'    CHECK(argc==3);',
               '    if (argc==2 && !strcmp(argv[1],"pressure")) return overlap(1);\n    CHECK(argc==3);')
(target/'probe.c').write_text(probe)
stats = (here/'overlap.in').read_text().split('\n',1)[1].split('for spec')[0]
body = change((src/'service.in').read_text(),'    for part in other @PARTS@; do',
              '    for part in other @PARTS@; do\n'+
              '        if test "$part" = first; then\n'+stats+"""
            memstats
            (cd "$cl"; /mnt/probe pressure)
            memstats
            stats
            echo OVERLAP-EXT-OK
        fi""")
if tight:
    body = change(body,'@ORDER@','25')
(target/'service.in').write_text(body)
subprocess.run([sys.executable,'-B',target/'test_guest.py','pair',sys.argv[1],
                sys.argv[2],'4b8516a9fd0d488a5e24e904acef08341be01c567954c9db40c8b806c631c104'],check=True)
