"""Controlled ext4 fixtures in a single no-NIC ARM926. Inputs pinned before boot."""
from pathlib import Path
from types import SimpleNamespace
import json
import os
import re
import shutil
import subprocess as sp
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from ext4 import run as legacy
from ext4.run import sha, pin, require, save, TMP

ID = '5a72d149-ccea-40f5-85d5-f176f4e3e5aa'
DEST = legacy.DEST.with_name('ext42')
CONTROL = HERE.parent/'rx2/control.c'
MODULES = ['sunrpc.ko', 'grace.ko', 'lockd.ko', 'nfsd.ko', 'nfs.ko', 'nfsv3.ko']
CASES = {'pair': '0 20 25 25 20 0', 'degraded': '25', 'enospc': '25', 'eio': '25'}


def replace(s, old, new):
    require(s.count(old) == 1, old)
    return s.replace(old, new)


def services(case):
    s = (legacy.ARCH/'guard1/services.sh').read_text()
    fixture = HERE.parent/'guest/fixture.in'
    pin(fixture, '8fbb985e055f8fe599a78cd4ad4d04f4ad75366ed2735624856e7503203aa4a2')
    helpers = fixture.read_text().split('arm 23\n')[0]
    helpers = replace(helpers, '/mnt/control "$1" "$dir/out"', '/mnt/control "$1" "$dir/out" 9:0 '+ID)
    body = (HERE/'service.in').read_text()
    parts = {'eio':'eio', 'enospc':'first'}.get(case, 'first rewrite')
    last = parts.split()[-1]
    result = (s[:s.index('rx=/sys/module')] + helpers + body + s[s.index('\nrestore_n\n'):])
    result = replace(result, '/mnt/probe verify rewrite;', '/mnt/probe verify @LAST@; /mnt/probe verify other;')
    for key, value in dict(UUID=ID, CASE=case, ORDER=CASES[case], LAST=last, PARTS=parts).items():
        result = result.replace('@'+key+'@', value)
    require('@' not in result.replace('$@',''), 'placeholder')
    return result, last


def run(case, label, kernel, digest):
    require(case in CASES and re.fullmatch('[a-z0-9-]+',label), 'case or label')
    pin(legacy.HERE/'run.py','fc63b081a02cabcfb9e7f2f5a585674e3a39f90305db8e058cf503cc096cf3b3')
    launch, paths, prior = legacy.inputs()
    pin(kernel/'native', digest)
    paths['kernel'] = kernel/'native'
    destination, scratch = DEST/label, TMP/label
    require(not scratch.exists() and not destination.exists(), 'new label required')
    destination.mkdir()
    services_sh, last = services(case)
    (destination/'services.sh').write_text(services_sh)
    sp.run(['sh','-n',destination/'services.sh'], check=True)
    inputs = {f.name:sha(f) for f in (HERE/'probe.c',HERE/'service.in',CONTROL,Path(__file__))}
    blobs = {name:sha(kernel/name) for name in ['native'] + MODULES}
    save(destination/'manifest.json', dict(case=case, inputs=inputs, blobs=blobs))

    def setup(folder, p, tag, mode, md, work):
        image, _ = launch.setup(folder, p, tag, mode, md, work)
        kit = folder/'kit'
        for name in MODULES:
            shutil.copyfile(kernel/name, kit/name)
            pin(kit/name, blobs[name])
        guest = kit/'guest.sh'
        text = replace(guest.read_text(), 'mkfs.ext4 -q -E', 'mkfs.ext4 -q -b 4096 -E')
        guest.write_text(text)
        for name in ('guest.sh','raid1.ko','note','payload','payload.sha'):
            pin(kit/name, prior['kit'][name])
        text = replace(text, '4096 -E', '4096 -U '+ID+' -E')
        final = 'umount "$data"\ne2fsck'
        guest.write_text(replace(text, final,
            '(cd "$data"; /mnt/probe verify '+last+'; /mnt/probe verify other)\necho REASSEMBLED-RO\n'+final))
        (kit/'services.sh').write_text(services_sh)
        for source in (HERE/'probe.c',CONTROL):
            pin(source, inputs[source.name])
            sp.run([p['cc'],'-O2','-static','-Wall','-Wextra','-Werror','-D_FILE_OFFSET_BITS=64',
                    source,'-o',kit/source.stem],check=True)
        pins = {f.name:sha(f) for f in sorted(kit.iterdir()) if f.name!='checks'}
        (kit/'checks').write_text(''.join(f'{h}  {n}\n' for n,h in pins.items()))
        image.unlink()
        sp.run(['mkfs.ext4','-qF','-d',kit,image,'24M'],check=True,stdout=sp.DEVNULL)
        pin(kernel/'native', digest)
        require(not any((d/'STOP').exists() for d in (DEST,DEST.parent,TMP)), 'STOP')
        return image, pins

    launch.base.setup = setup
    launch.base.pexpect = SimpleNamespace(spawn=launch.exact, EOF=launch.base.pexpect.EOF)
    try:
        launch.base.boot(paths,launch.base.CASES[1],'LDMIA-U','services',scratch,
                         legacy.LAB/'lab-results/raid1-opt-01/c')
    finally:
        for name in ('start.json', 'console', 'end.json'):
            if (scratch/name).is_file():
                shutil.copyfile(scratch/name, destination/name)
    print('GUEST-CLOSED', label)


if __name__ == '__main__':
    run(sys.argv[1], sys.argv[2], Path(sys.argv[3]), sys.argv[4])
