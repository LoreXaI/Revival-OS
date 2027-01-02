# SPDX-License-Identifier: GPL-3.0-or-later
"""Relocate GROW512 and build only its instrumented ARM926 guest, in scratch."""
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys

from read04.mdcheck.replay import apply, digest, require


def witness(code):
    for anchor, msg in [
        ('unsigned int kib = READ_ONCE(hdd_next_kib);\n\t\tstruct md_rdev *other;', r'''
		pr_info("R4 entry pending=%d seq=%llu next=%llu recovery=%lx degraded=%d rotmix=%d state=%lx\n",
			pending, (u64)mirror->seq_start, (u64)mirror->next_seq_sect,
			conf->mddev->recovery, conf->mddev->degraded, conf->nonrot_disks,
			mirror->rdev->flags);'''),
        ('hdd_recheck = !test_bit(Nonrot, &rdev->flags);', r'''
			if (hdd_recheck)
				pr_info("R4 check lba=%llu source=%d pending=%d\n",
					(u64)r1_bio->sector, disk, pending);'''),
        ('err_path || r1bio_existed);', r'''
	if (r1_bio->sector >= 31744 && r1_bio->sector <= 32768)
		pr_info("R4 pick lba=%llu len=%d slot=%d retry=%d ff=%d\n",
			(u64)r1_bio->sector, r1_bio->sectors, rdisk,
			err_path || r1bio_existed, !!test_bit(R1BIO_FailFast, &r1_bio->state));'''),
    ]:
        require(code.count(anchor)==1, anchor)
        code = code.replace(anchor, anchor+msg)
    return code


def build(root, dest):
    orig = root/'out/lab-results/grow512-191/guest/trial'
    base = dest/'base'
    src = base/'source'
    obj = base/'kernel/obj'
    z = 'arch/arm/boot/zImage'
    require(digest(orig/'kernel/obj'/z)=='0d64f053b60d4ec41c6fe751160059cdb4d45d4c94583e50d93570242f4dd5c8', 'guest')
    require(digest(orig/'kernel/obj/.config')=='50f26a7e27e617bc6f9913e99f226516609c309c1306256485e9d561942123c0', 'config')
    base.mkdir(parents=True)
    (base/'kernel').mkdir()
    for path in ('source','kernel/obj'):
        sp.run(['cp','-a',orig/path,base/path], check=True)
    for f in obj.rglob('*'):
        if f.is_symlink():
            name = os.readlink(f)
            if name.startswith('/'):
                require(name.startswith(str(orig)+'/'), name)
                f.unlink()
                f.symlink_to(name.replace(str(orig),str(base)))
        elif f.name.endswith('.cmd') or f.name=='Makefile':
            raw = f.read_bytes()
            if str(orig).encode() in raw:
                st = f.stat()
                f.write_bytes(raw.replace(str(orig).encode(),str(base).encode()))
                os.utime(f,ns=(st.st_atime_ns,st.st_mtime_ns))
    require((obj/'source').resolve()==src, 'relocation')
    raid = src/'drivers/md/raid1.c'
    require(raid.parent.resolve()==raid.parent and raid.is_symlink(), 'private')
    previous = raid.read_bytes()
    raid.unlink()
    raid.write_bytes(previous)
    policy = apply(raid.parent, base, 'relative512')
    raid.write_text(witness(policy.read_text()))
    cross = (obj/'drivers/md/.raid1.o.cmd').read_text().split()[2].removesuffix('gcc')
    os.environ.update(ARCH='arm', CROSS_COMPILE=cross)
    sp.run([src/'scripts/config','--file',obj/'.config','-e','VIRTIO_PCI','-e','VIRTIO_PCI_LEGACY','-e','SCSI_VIRTIO'], check=True)
    for targets in (['olddefconfig'], ['zImage', 'modules']):
        sp.run(['make','-s','-C',src,'O='+str(obj),'-j2',*targets], check=True)
    require('CONFIG_SCSI_VIRTIO=y' in (obj/'.config').read_text(), 'virtio')
    shutil.copyfile(obj/z, dest/'zImage')
    mod = dest/'raid1.ko'
    shutil.copyfile(obj/'drivers/md/raid1.ko',mod)
    sp.run([cross+'objcopy','--dump-section','.note.gnu.build-id='+str(dest/'note'),mod,dest/'tmp.ko'],check=True)
    pins = {f.name:digest(f) for f in (dest/'zImage',mod,policy,raid,obj/'.config',dest/'note')}
    (dest/'build.json').write_text(json.dumps(pins,indent=2,sort_keys=True)+'\n')


if __name__ == '__main__':
    build(*(Path(p).resolve() for p in sys.argv[1:]))
