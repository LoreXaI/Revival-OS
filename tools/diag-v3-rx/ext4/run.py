"""One private ARM926 at a time. Never attach a host device or interface."""
from pathlib import Path
import hashlib, json, os, re, runpy, shutil, signal, subprocess as sp, sys
import pexpect

HERE=Path(__file__).resolve().parent
LAB=Path(os.environ['R']).resolve()/'out'
SIM=LAB/'worktrees/kirkwood-sim/tools/kirkwood-sim'
G=Path(os.environ['G']).resolve()
ARCH=LAB/'lab-results/asym-01/c/converge'
DEST=LAB/'lab-results/diag-v3-rx/c/ext4'
TMP=Path(os.environ['TMPDIR']).resolve()
M=1<<20
PREFIX=16*M+37
SUFFIX=256*1024+17
os.umask(0o077)


def require(ok,why):
    if not ok: raise ValueError(why)


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def pin(path,expected):
    require(path.is_file() and sha(path)==expected,path)


def save(path,data):
    with path.open("x") as f:
        json.dump(data,f,indent=2,sort_keys=True)
        f.write("\n")


def inputs():
    require(TMP.parent==Path('/dev/shm') and not TMP.stat().st_mode & 0o077 and
            shutil.disk_usage(TMP).free>1<<30,'private tmpfs')
    pin(ARCH/'guard1/run/start.json','eca2f9523dcd20a9a3dbf80e551bb772fb5e7aaac205aad80b83d756bdf6f680')
    pin(G/'launch.py','c3918335477d9c2f48548132616688b0b1e0bbb2e16dd2ce2d8e0626ccf796b0')
    prior=json.loads((ARCH/'guard1/run/start.json').read_text())
    pin(G.parents[1]/'raid1-opt-01/guest/run.py',prior['runner'])
    pin(ARCH/'guard1/services.sh',prior['kit']['services.sh'])
    pin(SIM/'qk01/guest/__init__.py','1a018432613a939c25d6d538122ebd5f6e4db5d937d2172c422f54e5e4130846')
    sys.path[:0]=[str(G),str(SIM/'qk01')]
    import launch
    launch.src=LAB/'lab-results/raid1-opt-02/c/kit'
    loc=json.loads((SIM/'qk01/inputs.json').read_text())['paths']
    paths={k:LAB/loc[k] for k in ('qemu','system_arm','root_md','dtb','dtc')}
    paths['cc']=LAB/'legacy-compat/local/publication/legal-ts419/per-package/toolchain-external-bootlin/host/opt/ext-toolchain/bin/arm-linux-gcc'
    paths['kernel']=ARCH/'guarded/native'
    for k,path in paths.items(): pin(path, prior['boot'][k])
    return launch,paths,prior


def prepare(tmp,dest,mode):
    l,p,prior=inputs()
    from guest import seed_dtb
    seed_dtb(p,tmp/'arm.dtb')
    origin=LAB/'lab-results/raid1-opt-01/c'
    image,_=l.setup(tmp,p,'LDMIA-U','services',l.base.CASES[1],origin)
    kit=tmp/'kit'
    for module in 'sunrpc grace lockd nfsd nfs nfsv3'.split():
        name=module+'.ko'
        pin(ARCH/'guarded'/name,prior['kit'][name])
        shutil.copyfile(ARCH/'guarded'/name,kit/name)
    guest=kit/'guest.sh'
    guest.write_text(guest.read_text().replace('mkfs.ext4 -q -E','mkfs.ext4 -q -b 4096 -E'))
    for name in ('guest.sh','raid1.ko','note','payload','payload.sha'):
        pin(kit/name,prior['kit'][name])
    window=(ARCH/'guard1/services.sh').read_text().split('    for part in first rewrite; do')[0]
    require(window.count('for spec in 20 25 25 20; do')==1,'profile loop')
    window=window.replace('for spec in 20 25 25 20; do',f'for spec in {mode}; do')
    (kit/'services.sh').write_text(window+(HERE/'cut.inc').read_text())
    shutil.copyfile(HERE/'recover.sh',kit/'replay.sh')
    sp.run([p['cc'],'-O2','-static','-Wall','-Wextra','-Werror',HERE/'probe.c','-o',kit/'probe'],check=True)
    pins={f.name:sha(f) for f in sorted(kit.iterdir()) if f.name!='checks'}
    (kit/'checks').write_text(''.join(f'{h}  {n}\n' for n,h in pins.items()))
    image.unlink()
    sp.run(['mkfs.ext4','-qF','-d',kit,image,'24M'],check=True,stdout=sp.DEVNULL)
    for i in range(4):
        l.base.FIX['mbr_disk'](tmp/f'member{i}',68*M,[(0,0,0),(0,0,0),(0xfd,2048,128*1024)])
    save(dest/'start.json',dict(mode=mode,boot=prior['boot'],kit=pins,
         scripts={name:sha(HERE/name) for name in ('run.py','cut.inc','probe.c','recover.sh')}))
    shutil.copyfile(kit/'services.sh',dest/'services.sh')
    return p


def boot(tmp,dest,p,cut):
    require(not (DEST/'STOP').exists() and not (DEST.parent/'STOP').exists(),'STOP')
    opts=['-M','versatilepb','-cpu','arm926','-m','256','-nographic','-no-reboot',
          '-monitor','none','-audio','none','-nic','none','-kernel',str(p['kernel']),'-dtb',str(tmp/'arm.dtb'),
          '-append','root=/dev/sda rootwait ro rootflags=noload console=ttyAMA0,115200 init=/bin/sh panic=-1 loglevel=4 opt01.synthetic=1',
          '-drive',f'file={p["root_md"]},if=scsi,format=raw,readonly=on','-device','lsi53c895a,id=fixture']
    for i in range(5):
        d=tmp/f'member{i}' if i<4 else tmp/'kit.ext4'
        if not cut and i<2:
            fresh=tmp/('copy-'+dest.name+str(i))
            require(not fresh.exists(),'new replay copy')
            shutil.copyfile(d,fresh)
            require(sha(d)==sha(fresh),'copy')
            d=fresh
        require(d.is_file() and not d.is_symlink() and d.resolve().parent==tmp,'scratch file')
        opts+=['-drive',f'id=md{i},file={d},format=raw,if=none'+(',readonly=on' if i==4 else ''),
               '-device',f'scsi-hd,bus=fixture.0,drive=md{i},serial=FIXTURE-{i}']
    cmd='export PATH=/bin:/sbin:/usr/bin:/usr/sbin; mount -t proc proc /proc && mount -t sysfs sysfs /sys && mount -t tmpfs tmpfs /tmp && mount -t tmpfs tmpfs /run && mount -o ro,noload /dev/sdf /mnt && sh -e /mnt/'
    cmd+=('guest.sh LDMIA-U services raid1 2 1.0' if cut else 'replay.sh')
    log=dest/'console'
    with log.open('x') as out:
        g=pexpect.spawn(str(p['qemu']),opts,encoding='utf-8',codec_errors='replace',timeout=75)
        g.logfile_read=out
        try:
            g.expect(r'# $',timeout=25)
            g.sendline(cmd)
            if cut:
                marker=f'CUT-READY prefix={PREFIX} tail={SUFFIX}'
                require(g.expect([marker,r'# $'])==0,'missing prefix or crash marker')
                g.kill(signal.SIGKILL)
                g.expect(pexpect.EOF,timeout=10)
            else:
                g.expect(r'# $')
                require('REPLAY-PASS' in g.before,'missing replay')
                g.sendline('sync; umount /mnt; poweroff -f')
                g.expect('System halted instead',timeout=15)
        finally:
            g.close(force=True)
    if cut: require(g.signalstatus==signal.SIGKILL,'kill signal')
    text=log.read_text()
    require(not re.search('BUG:|WARNING: CPU:|Kernel panic|Oops:|Call trace:|PROBE-FAIL',text),'guest fault')
    save(dest/'end.json',dict(console=sha(log),signal=g.signalstatus if cut else None,
         original_members=[sha(tmp/f'member{i}') for i in range(2)]))


if __name__=='__main__':
    phase,label=sys.argv[1:3]
    require(re.fullmatch('[a-z0-9-]+',label),'label')
    tmp=TMP/label
    dest=DEST/label
    if phase=='cut':
        mode=int(sys.argv[3])
        require(mode in (20,25),'profile')
        tmp.mkdir()
        dest.mkdir()
        p=prepare(tmp,dest,mode)
        boot(tmp,dest,p,True)
    elif phase=='replay':
        _,p,prior=inputs()
        end=json.loads((dest/'end.json').read_text())
        require(end['signal']==9 and end['original_members']==[sha(tmp/f'member{i}') for i in range(2)],'crash input')
        replay=dest/'replay'
        replay.mkdir()
        boot(tmp,replay,p,False)
    else:
        raise ValueError('phase')
    print('PASS',phase,label)
