"""Generate a private ARM926 case from the pinned OPT-02 RAM launcher."""
from pathlib import Path
import argparse
import shutil
import sys

HERE = Path(__file__).resolve().parent
LAB = HERE.parents[2]
ORIG = LAB/'opt02phy/ram'
sys.path.insert(0,str(LAB/'asym01/rxcopy/guest'))
import stage
mods = 'sunrpc grace lockd nfsd nfs nfsv3'
plans = {
 'base':'0 0',
 'pair':'0 20 21 22 23 24 24 23 22 21 20 0',
 'small':'0 20 23 23 20 0',
 'mixed':'22 23 24',
 'ext':'20 25 25 20',
 'fault':'25',
 'persist':'25',
}


def setup(folder, kernel, profile, name):
    folder.mkdir(mode=0o700)
    kit=folder/'d16'
    kit.mkdir()
    for f in ['native'] + [m+'.ko' for m in mods.split()]:
        shutil.copyfile(kernel/f,kit/f)
    src=(ORIG/'guest.py').read_text()
    where='    manifest={'
    assert src.count(where)==1
    src=src.replace(where,'''    for mod in (HERE/'d16').glob('*.ko'):
        (kit/mod.name).write_bytes(mod.read_bytes())
'''+where)
    shell=stage.render('pair')
    prefix,rest=shell.split('rx=$(echo',1)
    suffix=rest[rest.index('\nrestore_n\n'):]
    pre='''for m in @MODS@; do
    insmod /mnt/$m.ko
    test -d /sys/module/$m
done
echo MODULES-READY
echo @HOST@ >/proc/sys/kernel/hostname
'''
    prefix=prefix.replace('umask 077','umask 077\n'+pre.replace('@MODS@',mods).replace('@HOST@',name))
    prefix=prefix.replace('size=48m','size=72m')
    body=(HERE/'window.in').read_text().replace('@PROFILES@',plans[profile]).replace('@CASE@',profile)
    if profile in ('ext','fault','persist'):
        src=src.replace("    if suite in ('streambig','rabig'):", """
    g.write_text(orig.replace('mkfs.ext4 -q -E','mkfs.ext4 -q -b 4096 -E'))
    if suite in ('streambig','rabig'):""")
        prefix=prefix[:prefix.index('mount -t tmpfs -o size=')] + (HERE/'storage.in').read_text() + prefix[prefix.index('ino=$(stat'):]
        suffix=suffix.replace('umount "$dir"',(HERE/'remount.in').read_text())
    if profile=='persist':
        name += '1234'
        prefix=prefix.replace('echo '+name[:-4]+' >','echo '+name+' >')
        body=body.replace('first rewrite','first').replace('verify rewrite','verify first')
        suffix=suffix.replace('verify rewrite','verify first')
    probe=(LAB/'asym01/rxcopy/guest/probe.c').read_text()
    probe=probe.replace('(8*M+37)','(16*M+37)')
    if profile in ('ext','fault','persist'):
        probe='#include <sys/vfs.h>\n'+probe.replace('    int p=open', '''    if(!strcmp(argv[1],"storage")){
        struct statfs s;
        check(!statfs(".",&s) && s.f_type==0xef53 && s.f_bsize==4096);
        puts("BLOCK4096 OK");
        return 0;
    }
    int p=open''')
    if profile=='mixed':
        probe=probe.replace('int main(', (HERE/'mixed.in').read_text()+'\nint main(')
        probe=probe.replace('    int p=open', '    if(argc==3 && !strcmp(argv[1],"seed")) return seed(argv[2]);\n    int p=open')
    (folder/'services.sh').write_text(prefix+body+suffix)
    (folder/'guest.py').write_text(src)
    (folder/'probe.c').write_text(probe)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('folder',type=Path)
    p.add_argument('kernel',type=Path)
    p.add_argument('profile',choices=plans)
    p.add_argument('--short',action='store_true')
    a=p.parse_args()
    setup(a.folder,a.kernel,a.profile,'guest1' if a.short else 'guest12345678901234567')
