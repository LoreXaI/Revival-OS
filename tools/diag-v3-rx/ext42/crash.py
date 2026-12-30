"""Rerun the RX1 journal cut on gated RX2. Only unmodified final guest kernel."""
import shutil
import subprocess as sp
import sys
from pathlib import Path
from test_guest import HERE, DEST, TMP, ID, MODULES, CONTROL, legacy, pin, sha, save, replace, require
import json
FINAL='4b8516a9fd0d488a5e24e904acef08341be01c567954c9db40c8b806c631c104'

def read(path):
    return json.loads(path.read_text())


def prepare(tmp, dest, kernel):
    # Reuse the complete identity checks and payload of RX1, then re-seal the new image.
    seed = tmp/'seed'
    seed.mkdir()
    p = legacy.prepare(tmp,seed,25)
    kit = tmp/'kit'
    pin(kernel/'native',FINAL)
    p['kernel'] = kernel/'native'
    for m in MODULES:
        shutil.copyfile(kernel/m, kit/m)
    guest = kit/'guest.sh'
    guest.write_text(replace(guest.read_text(),'4096 -E','4096 -U '+ID+' -E'))
    base = (kit/'services.sh').read_text().split('rx=/sys/module')[0]
    helper = (HERE.parent/'guest/fixture.in').read_text().split('arm 23\n')[0]
    helper = replace(helper,'/mnt/control "$1" "$dir/out"','/mnt/control "$1" "$dir/out" 9:0 '+ID)
    body = '''test -e /proc/revival_rx2
test "$(cat /sys/block/md0/dev)" = 9:0
for spec in 25; do
    b=5
    echo 262144 >"$block"
    : >"$dir/out"
    arm "$spec"
    start_n
    test "$(cat "$block")" = 262144
    mount_client
'''
    script = base+helper+body+(legacy.HERE/'cut.inc').read_text()
    (kit/'services.sh').write_text(script)
    (dest/'services.sh').write_text(script)
    sp.run(['sh','-n',kit/'services.sh'],check=True)
    sp.run([p['cc'],'-O2','-static','-Wall','-Wextra','-Werror','-D_FILE_OFFSET_BITS=64',
            CONTROL,'-o',kit/'control'],check=True)
    pins={f.name:sha(f) for f in sorted(kit.iterdir()) if f.name!='checks'}
    (kit/'checks').write_text(''.join(f'{h}  {n}\n' for n,h in pins.items()))
    image=tmp/'kit.ext4'
    image.unlink()
    sp.run(['mkfs.ext4','-qF','-d',kit,image,'24M'],check=True,stdout=sp.DEVNULL)
    scripts=read(seed/'start.json')['scripts']
    scripts.update({f.name:sha(f) for f in (HERE/'crash.py', CONTROL, HERE.parent/'guest/fixture.in')})
    save(dest/'start.json',dict(mode=25,boot={k:sha(v) for k,v in p.items()},kit=pins,scripts=scripts))
    return p


def run(phase, label, kernel):
    require(label.isalnum() and phase in ('cut','replay'),'phase')
    tmp, dest = TMP/label, DEST/label
    if phase=='cut':
        tmp.mkdir()
        dest.mkdir()
        p=prepare(tmp,dest,kernel)
    else:
        _,p,_=legacy.inputs()
        p['kernel']=kernel/'native'
        start=read(dest/'start.json')
        end=read(dest/'end.json')
        require(start['boot']=={k:sha(v) for k,v in p.items()} and end['signal']==9,'boot')
        require(end['original_members']==[sha(tmp/f'member{i}') for i in range(2)],'cut image')
        require(end['console']==sha(dest/'console'),'console')
        require(read(dest/'media.json')['kit']==sha(tmp/'kit.ext4'),'kit')
        dest=dest/'replay'
        dest.mkdir()
    pin(p['kernel'],FINAL)
    require(not any((d/'STOP').exists() for d in (DEST,DEST.parent,TMP)), 'STOP')
    legacy.boot(tmp,dest,p,phase=='cut')
    if phase=='cut':
        save(dest/'media.json',dict(kit=sha(tmp/'kit.ext4')))
    print('JOURNAL',label,phase)


if __name__=='__main__':
    run(sys.argv[1],sys.argv[2],Path(sys.argv[3]))
