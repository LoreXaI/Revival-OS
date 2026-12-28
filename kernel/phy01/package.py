#!/usr/bin/env python3
"""Build a private offline kit from two builds. Regular files only."""
from pathlib import Path
import argparse, datetime, gzip, hashlib, json, os, re, runpy, shutil, tempfile, zlib
import subprocess as sp

ROOT = Path(__file__).resolve().parents[2]
pair = runpy.run_path(str(ROOT/'kernel/candidate-191/pair.py'))
NOR, KIT, BOOT = (pair[k] for k in ('NOR','KIT','BOOT'))
read, require, digest = (pair[k] for k in ('read','require','digest'))
P1='b4a5403abf2528fe82fd61ae058fe2ba23d5756993fce432f3ccea2c14aa54c2'
REL='6.12.119-lcd-lab-revival-direct-services'
LIB='lib/modules/'+REL+'/'
OLD={
    'drivers/ata/sata_mv.ko':'5602fdb349bd6f4842f71c6f33419deddd190b955d671a4ceda3ed81e7c73b68',
    'drivers/md/md-mod.ko':'212c0b97a5dd1718cb6ec135deccc915ffec3f81f4b0984e01f4b6c5f502131c',
    'drivers/crypto/marvell/cesa/marvell-cesa.ko':'01da445cada7adc181c48cdfb3e3b4083affcbe9f05d0de64abeaace95c3346c'}
def cpio(raw, replacements):
    out=bytearray()
    for path,sha in OLD.items():
        name=(LIB+'kernel/'+path).encode()+b'\0'
        require(raw.count(name)==1,'unique CPIO entry')
        at=raw.index(name)-110
        require(raw[at:at+6]==b'070701','newc')
        pos=(at+110+len(name)+3)&~3
        size=int(raw[at+54:at+62],16)
        require(digest(raw[pos:pos+size])==sha,path)
        data=replacements[path]
        raw=(raw[:at+54]+b'%08X'%len(data)+raw[at+62:pos]+data+
             bytes(-len(data)%4)+raw[(pos+size+3)&~3:])
    blob=raw.rstrip(b'\0')+b'\0'
    require(blob.endswith(b'TRAILER!!!\0'),'CPIO trailer')
    raw=blob+bytes(-len(blob)%512)
    result=gzip.compress(raw,mtime=0)
    require(len(result)<=9<<20 and gzip.decompress(result)==raw,'gzip')
    return result.ljust(9<<20,b'\0'),(9<<20)-len(result)

def debug(image,cmd):
    p=sp.run(['debugfs','-R',cmd,image],check=True,capture_output=True)
    require(len(p.stderr.splitlines())==1,cmd)
    return p.stdout

def overlay(image,replacements,baseline):
    # Same deterministic ext4 metadata policy as candidate-191/compose.py.
    with tempfile.TemporaryDirectory() as temp:
        commands=[]
        for path,data in replacements.items():
            dest='/'+LIB+'kernel/'+path
            require(digest(debug(image,'cat '+dest))==baseline[path],dest)
            stat=debug(image,'stat '+dest)
            mode=re.search(rb'Type: regular\s+Mode:\s+(0[0-7]{3})',stat)[1].decode()
            require(b'Links: 1 ' in stat and re.search(rb'User:\s+0\s+Group:\s+0',stat),'regular root module')
            stamps=re.findall(rb'^\s*(\w+time): (0x[0-9a-f]{8}):([0-9a-f]{8}) -- ',stat,re.M)
            require(len(stamps)==4,dest)
            leaf=Path(dest).name
            (Path(temp)/leaf).write_bytes(data)
            commands.extend([f'rm {dest}',f'write {leaf} {dest}',f'set_inode_field {dest} mode 010{mode}'])
            for field, stamp, extra in stamps:
                prefix=f'set_inode_field {dest} {field.decode()}'
                commands.extend([prefix+' '+stamp.decode(),prefix+'_extra 0x'+extra.decode()])
        header=sp.check_output(['dumpe2fs','-h',image],stderr=sp.PIPE,text=True)
        date=re.search(r'^Last write time:\s*(.+)$',header,re.M)[1]
        epoch=datetime.datetime.strptime(date,'%a %b %d %H:%M:%S %Y').replace(tzinfo=datetime.timezone.utc)
        env=dict(os.environ,E2FSPROGS_FAKE_TIME=str(int(epoch.timestamp())))
        (Path(temp)/'cmd').write_text('\n'.join(commands)+'\n')
        p=sp.run(['debugfs','-w','-f','cmd',image],cwd=temp,env=env,capture_output=True,check=True)
        require(len(p.stderr.splitlines())==1,p.stderr)
    for path,data in replacements.items():
        require(debug(image,'cat /'+LIB+'kernel/'+path)==data,'readback')
    sp.run(['e2fsck','-fn',image],check=True,stdout=sp.DEVNULL)

def build(a):
    old=read(a.stock/KIT['KERNEL_NAME'],'6f23c4f91ce9e44790cc3d2f8df6906eb9bcb3928587a40f28e1a9118e3a3b2a')
    ram=read(a.stock/KIT['ROOTFS_NAME'],'217a04359f43607524f885fec439ab102dbcc9854ce5780844b66fe95ff0a86b')
    dtb=read(a.dtb,'5864b79f62f17c212a2459d99eed70e85aee853463e56a6f064c7c7d67e96c9a')
    read(a.p1,P1)
    read(a.base/BOOT/'zImage','a94678e0d7991f0738a6539902b8519e9b1a46e7880d5a50ca7a2c4e23146530')
    syms=read(a.base/'obj/Module.symvers','daf240c89b4283916ac8cb6ac37858da63297f35cbfb91575d5b1247d50cf9fb')
    for b in (a.base,a.first,a.second):
        read(b/'obj/.config','e6f1dd0846f208efe38330dc95c6bc0ce3b46c450e68a847b108ae424d547d06')
    matched={}
    for path in ('notes','obj/System.map','obj/vmlinux','obj/Module.symvers',BOOT/'compressed/vmlinux',BOOT/'zImage'):
        matched[str(path)]=digest(read(a.first/path))
        read(a.second/path,matched[str(path)])
    symbols=read(a.first/'obj/Module.symvers').splitlines(keepends=True)
    additions=[l for l in symbols if b'\tphy01_' in l]
    require(b''.join(l for l in symbols if l not in additions)==syms and
            {l.split()[1] for l in additions}=={b'phy01_mask',b'phy01_port',b'phy01_tag',b'phy01_put'},'symbol delta')
    base=pair['modules'](a.base)
    mods=pair['modules'](a.first)
    require(len(base)==50 and base.keys()==mods.keys() and mods==pair['modules'](a.second),'module set')
    require({k for k in mods if mods[k]!=base[k]}==set(OLD),'module delta')
    require(mods['fs/ext4/ext4.ko']=='bb83c1c65ca43caaa930206fa53558539f88d9eb3cc4db311fcdf47e1a9c1672','ext4')
    replacements={}
    def mod(b,k):
        return b/'modules'/LIB/'kernel'/k
    for k in OLD:
        replacements[k]=read(mod(a.first,k),mods[k])
        for field in ('depends','vermagic','alias','parm'):
            v=[sp.check_output(['modinfo','-F',field,mod(b,k)]) for b in (a.first,a.base)]
            require(v[0]==v[1],field)
    z=read(a.first/BOOT/'zImage')
    body=z+dtb
    offset=NOR['check_dtb'](body,dtb)
    resident=NOR['check_decompression'](body,offset,a.first/'obj/vmlinux',a.first/BOOT/'compressed/vmlinux')
    pack=runpy.run_path(str(ROOT/'buildroot/full-system/direct-rootfs1/pack.py'))
    require(0x8000+resident<pack['ROOTFS1_RAM'],'RAM overlap')
    image=NOR['legacy'](body,2,0,NOR['Z_ENTRY'],b'Revival PHY01 DIAG v1')
    require(NOR['payload'](image,2,0)==(body,NOR['Z_ENTRY'],NOR['Z_ENTRY']),'image')
    rescue,free=cpio(zlib.decompress(ram,31),replacements)
    a.output.mkdir(mode=0o700)
    forward=pair['emit'](a.output/'forward',image,rescue)
    back=pair['emit'](a.output/'return',old,ram)
    require(back=='ec53dde349cdddf75a1e0826d65916186d1b6cc6eeeba1ae9cee4a63dda08f87','96 return')
    target=a.output/'diag.ext4'
    shutil.copyfile(a.p1,target)
    overlay(target,replacements,base)
    for name in ('modules.dep','modules.alias','modules.order','modules.builtin'):
        path='cat /'+LIB+name
        require(debug(a.p1,path)==debug(target,path),name)
    require(read(a.p1,P1)!=read(target),'p1 delta')
    return dict(schema=1,installed=False,signed_for_device=False,artifacts=matched,
                compared_modules=len(mods),module_sha256={k:mods[k] for k in OLD},
                dtb=digest(dtb),uImage=digest(image),resident_B=resident,image_B=len(image),
                prefix_free_B=KIT['KERNEL_PREFIX']-len(image),rootfs=digest(rescue),rootfs_free_B=free,
                p1=digest(read(target)),return_p1=P1,forward=forward,rollback=back)

if __name__=='__main__':
    os.umask(0o077)
    os.environ.update(LC_ALL='C', TZ='UTC')
    parser=argparse.ArgumentParser()
    for key in ('base','first','second','stock','dtb','p1','output'):
        parser.add_argument(key,type=lambda name:Path(name).absolute())
    args=parser.parse_args()
    data=json.dumps(build(args),sort_keys=True,indent=2)+'\n'
    (args.output/'diag.json').write_text(data)
    print(data,end='')
