# SPDX-License-Identifier: GPL-3.0-or-later
"""Recreate one unsigned experimental root. No block devices, mounts or signing."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import shutil
import subprocess as sp
import tempfile

ROOT=Path(__file__).resolve().parents[2]
BASE='b9f89c0c7442ae9b787d5a4923a5e6812a0ef3bd65a8c0fb6f819de4bb6eed2f'
CLOCK='1797724800'
SCRIPTS = [
    'apps/amule/revival-amule','apps/media/revival-media',
    'buildroot/full-system/revival-rtorrent','buildroot/full-system/revival-supervise',
    'buildroot/full-system/storage-maintenance/revival-storage-maintenance',
    'buildroot/full-system/storage-protection/storage-protection-actions',
    'buildroot/full-system/storage-layout/storage-raid-boot',
    'buildroot/full-system/storage-protection/storage-protection.sh',
    'buildroot/package/revival-lan-observer/revival-observer-auto',
]

def check(ok,why):
    if not ok:
        raise ValueError(why)

def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def compose(profile,base,objects,out,manifests):
    os.umask(0o077)
    os.environ.update(LC_ALL='C', TZ='UTC', E2FSPROGS_FAKE_TIME=CLOCK)
    check(base.is_file() and base.stat().st_size==128<<20 and sha(base)==BASE,'P0')
    record=json.loads(manifests.read_bytes())[profile]
    check(record['base']==BASE and record['profile']==profile,'profile')
    out.mkdir(mode=0o700)
    image=out/'S1.ext4'
    shutil.copyfile(base,image)
    commands=[]
    with tempfile.TemporaryDirectory(dir=out) as d:
        work=Path(d)
        files={Path(src).name:ROOT/src for src in SCRIPTS}
        for i,(name,entry) in enumerate(sorted(record['entries'].items())):
            check(name.startswith('usr/') and all(c.isalnum() or c in '-._/' for c in name)
                  and '..' not in name, 'target')
            mode=int(entry['mode'],8)
            check(mode in (0o755,0o775,0o644),'mode')
            obj=Path(name).name
            source=files.get(obj,objects/obj)
            if entry['previous'] is not None:
                before=work/f'previous-{i}'
                sp.run(['debugfs','-R',f'dump /{name} {before.name}',image],
                       cwd=work,check=True,capture_output=True)
                check(sha(before)==entry['previous'],name)
                if obj=='revival-media':
                    # The installed image already carries the independent resume-volume overlay.
                    patch=sp.check_output(['git','diff','ab2001c','--','apps/media/revival-media'],cwd=ROOT)
                    source=work/'media'
                    shutil.copyfile(before,source)
                    sp.run(['patch','-s','--batch','--fuzz=0',source],input=patch,check=True)
                commands.append('rm /'+name)
            else:
                check(name=='usr/libexec/revival-observer/web-watch','new object')
            check(sha(source)==entry['sha256'],name)
            (work/f'object-{i}').symlink_to(source)
            commands.extend([f'write object-{i} /{name}',f'set_inode_field /{name} mode 010{mode:04o}'])
            for attr in ('atime','mtime','ctime','crtime'):
                commands.append(f'set_inode_field /{name} {attr} @{CLOCK}')
        proc=sp.run(['debugfs','-w','-f','-',image],cwd=work,text=True,
                    input='\n'.join(commands)+'\n',capture_output=True,check=True)
        check(len(proc.stderr.splitlines())==1,'debugfs')
    sp.run(['e2fsck','-fn',image],check=True,stdout=sp.DEVNULL)
    check([sha(image)]*2==record['replicas'] and sha(base)==BASE,'image drift')
    print(profile,sha(image))

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('profile',choices=('P1','P2','P3'))
    for arg in ('base','objects','out','manifests'):
        parser.add_argument(arg,type=lambda s:Path(s).absolute())
    compose(**vars(parser.parse_args()))
