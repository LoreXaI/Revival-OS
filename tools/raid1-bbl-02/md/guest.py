"""Private ARM926 EFI-free guest. No networking or host block devices."""
from pathlib import Path
import json, os, sys, shutil, subprocess as sp
from types import SimpleNamespace
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/'raid1-bbl-01'))
from g13 import require,sha
from sparse import clone

def inputs(lab,v,p1):
    guest=v/'tools/raid1-opt-02/guest'
    require(sha(guest/'launch.py')=='c3918335477d9c2f48548132616688b0b1e0bbb2e16dd2ce2d8e0626ccf796b0','launcher')
    sys.path.insert(0,str(guest))
    import launch as l
    b=l.base
    require(sha(b.HERE/'run.py')=='6a76c359d0218293a89ac3c816d4a86f23781278d0f2f0c479bc3323f025280f','fixture')
    l.src=lab/'lab-results/raid1-opt-02/c/kit'
    loc=json.loads((lab/'worktrees/kirkwood-sim/tools/kirkwood-sim/qk01/inputs.json').read_text())['paths']
    p={k:lab/loc[k] for k in ('qemu','system_arm','dtc','dtb')}
    p['cc']=lab/'legacy-compat/local/publication/legal-ts419/per-package/toolchain-external-bootlin/host/opt/ext-toolchain/bin/arm-linux-gcc'
    p['kernel']=l.src/'native'
    expected=json.loads((lab/'lab-results/raid1-bbl-01/c/m2/1/start.json').read_text())['boot']
    for k,path in p.items(): require(sha(path)==expected[k],k)
    p['root_md']=p1
    require(p1.is_file() and sha(p1)=='2dbe2c52c5c21eb3ade86d76ad8b437a37fbd554ca72ee1824c2f8e4efd19a40','root')
    return l,p

def boot(lab,v,p1,dest,script,seed=None,extra=None,inject=None,persistent=False,partitioned=False):
    l,p=inputs(lab,v,p1)
    b=l.base
    if inject is not None:
        from g13 import KERNEL
        require(inject in ('direct','recover','sb0','sb1') and seed.is_dir(), 'fault case')
        p['kernel']=v/'trace/obj/arch/arm/boot/zImage'
        require(sha(p['kernel'])==KERNEL,'G13')
    work=lab/'lab-results/raid1-opt-01/c'
    require(not dest.exists() and not (dest.parent/'STOP').exists(),'new output')
    def install(folder,p,tag,mode,case,work):
        image,_=l.setup(folder,p,tag,mode,case,work)
        kit=folder/'kit'
        g=kit/'guest.sh'
        require(sha(g)=='45086baa6caf450746a2f09dc6d75101af7447d0998f082b2dd13a5e917be3bb','shell')
        text=g.read_text().split('if test "$level" = single; then dev=')[0]
        text+='mdadm --version\n'+script.read_text()+'\necho "VERIFIED $tag $mode $level $count $metadata"\n'
        if inject:
            text=text.replace('6.12.119-opt01','6.12.119')
            text=(text[:text.index('if test "$level" = raid1; then')]+
                  'test -r /sys/module/raid1/parameters/read_region_kb\n'+text[text.index('step=1'):])
            text=text.replace('@INJECTION@',inject)
        g.write_text(text)
        shutil.copyfile(g,dest/'guest.sh')
        if extra:
            for src in sorted(extra.iterdir()):
                require(src.is_file() and not src.is_symlink() and
                        not (kit/src.name).exists() and src.name.isascii() and
                        not any(c.isspace() for c in src.name), 'extra file')
                shutil.copyfile(src,kit/src.name)
                (kit/src.name).chmod(0o755)
        pins={f.name:sha(f) for f in sorted(kit.iterdir()) if f.name!='checks'}
        (kit/'checks').write_text(''.join(f'{h}  {n}\n' for n,h in pins.items()))
        image.unlink()
        sp.run(['mkfs.ext4','-qF','-d',kit,image,'20M'],check=True,stdout=sp.DEVNULL)
        return image,pins
    def transport(cmd,opts,**kw):
        require(opts[opts.index('-nic')+1]=='none','offline')
        if partitioned:
            # The cold-storage scanner requires a real partition under sysfs.
            # Wrap the pinned filesystem, never modify or mount it on the host.
            root=opts.index('-append')+1
            require(opts[root].startswith('root=/dev/sda '), 'root device')
            opts[root]=opts[root].replace('root=/dev/sda ', 'root=/dev/sda1 ', 1)
            size=p1.stat().st_size
            disk=Path(next(a.split('file=')[1].split(',')[0] for a in opts if a.startswith('id=md0,file='))).parent/'system'
            require(size%512==0 and dest in disk.parents and not disk.exists(), 'system fixture')
            b.FIX['mbr_disk'](disk,size+(2<<20),[(0x83,2048,size//512)])
            with disk.open('r+b') as out, p1.open('rb') as src:
                out.seek(1<<20)
                shutil.copyfileobj(src,out)
            opts[opts.index(f'file={p1},if=scsi,format=raw,readonly=on')]=f'file={disk},if=scsi,format=raw,readonly=on'
        for idx in (0,1):
            arg,=[s for s in opts if s.startswith('id=md%d,file='%idx)]
            old=Path(arg.split('file=')[1].split(',')[0])
            require(old.name=='member%d'%idx and old.is_file() and dest in old.parents,'scratch')
            new=dest/old.name
            if seed: clone(seed/old.name,new)
            else: old.rename(new)
            opts[opts.index(arg)]=arg.replace(str(old),str(new))
        if persistent:
            arg,=[s for s in opts if s.startswith('id=md2,file=')]
            old=Path(arg.split('file=')[1].split(',')[0])
            require(old.name=='member2' and old.is_file() and dest in old.parents,'scratch state')
            new=dest/'state.img'
            if (seed/'state.img').exists():
                s=seed/'state.img'
                require(s.is_file() and not s.is_symlink() and s.stat().st_size==68<<20,'state')
                with new.open('xb') as f, s.open('rb') as previous:
                    shutil.copyfileobj(previous,f)
            else:
                old.rename(new)
            opts[opts.index(arg)]=arg.replace(str(old),str(new))
        if inject:
            opts[opts.index('lsi53c895a,id=fixture')]='virtio-scsi-pci,id=fixture'
            role={'direct':0, 'recover':2, 'sb0':0, 'sb1':1}[inject]
            sector=133104 if inject.startswith('sb') else 34816
            arg,=[s for s in opts if s.startswith('id=md%d,file='%role)]
            rule=dest/'write.conf'
            rule.write_text(f'[inject-error]\nevent = "none"\nerrno = "5"\niotype = "write"\nsector = "{sector}"\nonce = "off"\nimmediately = "off"\n')
            opts[opts.index(arg)]=arg.replace('file=',f'file=blkdebug:{rule}:')
            opts.extend(['-D',str(dest/'trace'),'-trace','enable=scsi_disk_check_condition',
                         '-trace','enable=scsi_disk_dma_command_WRITE'])
        return l.exact(cmd,opts,**kw)
    b.setup=install
    b.pexpect=SimpleNamespace(spawn=transport,EOF=b.pexpect.EOF)
    b.boot(p,b.CASES[1],'LDMIA-U','bbl',dest,work)

if __name__=='__main__':
    os.umask(0o077)
    boot(*(Path(s).resolve() for s in sys.argv[1:]))
