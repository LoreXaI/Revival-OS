"""One disposable VersatilePB. The only wire is a private socketpair."""
from pathlib import Path
import os, socket, subprocess as sp, sys, hashlib, shutil
os.umask(0o077)
here = Path(__file__).resolve().parent
lab = Path(os.environ['R'])/'out'
root = Path(os.environ['G'])
kernel, plan, tag = sys.argv[1:]
if kernel not in ('base','dual','trace','hr','tx','hrtx') or not tag.isalnum() or plan not in (
        'plain','wire','perf','reverse','nfs','nfsback','txwire','txperf','txreverse','pause','nfsmoke'):
    raise ValueError('unknown guest or plan')
dest = root/tag
dest.mkdir()
kit = dest/'kit'
kit.mkdir()
image = lab/'lab-results/smart-final-01/c/combined-8/candidate.ext4'
dtb = lab/'legacy-compat/out/phase5-services-qemu/versatile-pb.dtb'
def sha(f):
    with f.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()
if sha(image) != '464d73db847e8dc7cf052d7cfb195f2ac49827eff6c28b15b79bf20a881fdd4a' or sha(dtb)!='c206bc0262f5573d19b640473b989c6b72a35b3171c70ff33add562e951cd216':
    raise ValueError('guest inputs')
for m in ('nfs','nfsv3','nfsd','lockd','grace','sunrpc'):
    shutil.copyfile(root/kernel/(m+'.ko'),kit/(m+'.ko'))
for name in ('ns',) if plan=='nfsmoke' else ('ns','bench'):
    if (here/(name+'.c')).exists():
        sp.run([os.environ['CC'],'-O2','-static','-Wall','-Wextra','-Werror',here/(name+'.c'),'-o',kit/name],check=True)
shutil.copyfile(here/'run.sh',kit/'run')
sp.run(['mkfs.ext4','-qF','-d',kit,dest/'tools','16M'],check=True)
q = [os.environ['QA'],'-M','versatilepb','-cpu','arm926','-m','256','-smp','1',
     '-nographic','-no-reboot','-audio','none','-monitor','none',
     '-kernel',root/kernel/'zImage','-dtb',dtb,'-append',
     'console=ttyAMA0,115200 root=/dev/sda rootwait ro rootflags=noload init=/bin/sh panic=-1']
for disk in (image,dest/'tools'):
    q += ['-drive',f'file={disk},if=scsi,format=raw,snapshot=on']
left,right=socket.socketpair()
with left,right,(dest/'console').open('xb') as log:
    for i,fd in enumerate([left,right]):
        q += ['-netdev',f'socket,id=q{i},fd={fd.fileno()}','-device',f'rtl8139,netdev=q{i},mac=52:54:00:12:34:0{i},romfile=']
    if plan not in ('perf','reverse') and kernel in ('trace','tx','hrtx'):
        q += ['-object',f'filter-dump,id=pcap,netdev=q0,file={dest}/wire.pcap,maxlen=128']
    import time
    p=sp.Popen(q,pass_fds=(left.fileno(),right.fileno()),stdin=sp.PIPE,stdout=log,stderr=sp.STDOUT,
               env=dict(os.environ,TMPDIR=str(dest)))
    try:
        for i in range(600):
            if b'# ' in (dest/'console').read_bytes()[-256:] or p.poll() is not None:
                break
            time.sleep(.1)
        p.communicate(input=('mount -t proc proc /proc && mount -t sysfs sys /sys && mount -t tmpfs tmpfs /tmp && mount -t tmpfs tmpfs /run && mount -o ro,noload /dev/sdb /mnt && sh -e /mnt/run '+plan+'; echo FINISH=$?; sync; reboot -f\n').encode(),timeout=900)
    finally:
        if p.poll() is None:
            p.kill()
            p.wait()
raw=(dest/'console').read_bytes()
if b'FINISH=0' not in raw or b'BUG:' in raw or b'WARNING:' in raw or b'Oops:' in raw:
    raise RuntimeError(raw[-600:])
print(kernel,plan,sha(dest/'console'))
