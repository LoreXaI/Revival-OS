"""Rebind the archived TX-RA image pair to the installed H3 userland. No device I/O."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess

TX = 'bc4eb77a5571948c287a6b227961d13d7effa6f0659fb4454b19aea9ae48f0dc'
P1 = 'bfbc1f3f0bfc10fc9ff207bb485934a61af4394a116b252335ed2ffcb13caebe'
META = '050f36e8e10500c3e620e74d6f56d7d0edd504376300dca81ec94338b9f8de6f'
SCRIPT = '0b619d7e1d331a3c779b540e3769ae8bb5955d6c66e6d2861e980e1f012aff21'
BASE = '0e5b5064e5a1bcd48c7fad2f4c060167e79d7d52'


def check(ok, what):
    if not ok:
        raise ValueError(what)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path, expected):
    check(path.is_file() and not path.is_symlink(), str(path))
    data = path.read_bytes()
    check(sha(data)==expected, str(path))
    return data


def package(repo, lab, out):
    recipe = repo/'kernel/hr-softirq-01/package.py'
    read(recipe, SCRIPT)
    hr = runpy.run_path(str(recipe))
    prev = lab/'diag-v3/c/grow512/kit'
    tx = json.loads(read(prev/'diag.json', TX))
    curr = lab/'raid1-bbl-02/a/v2'
    meta = json.loads(read(curr/'p1.json', META))
    p1 = curr/'candidate.ext4'
    read(p1, P1)
    check(meta['p1']==P1 and meta['kernel']==tx['return_notes'] and
          meta['modules']==tx['module_notes'] and meta['fdt']==tx['dtb'], 'base')
    base = lab/'hr-softirq-01/a/base'
    _, modules = hr['check_build'](base, False)
    check(tx['config']==hr['CONFIG'] and tx['symvers']==hr['SYMVERS'] and
          tx['modules_digest']==hr['inventory'](modules), 'module ABI')
    # Only the required input digest changes. Re-run every catalogue and file check.
    fn = hr['check_p1']
    fn.__globals__['P1'] = P1
    details = fn(p1, modules)
    check(details['modules_digest']==tx['p1_details']['modules_digest'], 'catalogue')
    def get(image, path):
        check(path.startswith('/') and '..' not in path, 'p1 path')
        proc = subprocess.run(['debugfs','-R','cat '+path, image],check=True,capture_output=True)
        check(proc.stdout and len(proc.stderr.splitlines())==1, path)
        return proc.stdout
    for name,pin in meta['files'].items():
        check(sha(get(p1,name))==pin, name)
    old = lab/'opt-02-phy/a/p1/combined/candidate.ext4'
    read(old, tx['p1'])
    dep = '/'+hr['LIB']+'modules.dep'
    check(get(p1,dep)==get(old,dep), 'module dependencies')
    dtb = read(lab/'eth-06/a/napi96/dtb-a/H3-01B.dtb', tx['dtb'])
    back, baseline = hr['make_image'](base,dtb,False)
    check(baseline==tx['baseline'], 'H3 binary')
    root = 'RootFS1-stock.bin'
    image = 'revival-direct.uImage'
    ram = read(prev/'return'/root, tx['rootfs'])
    check(hr['check_cpio'](prev/'return'/root,modules)==tx['cpio'], 'early boot')
    check(read(prev/'forward'/root,tx['rootfs'])==ram and
          read(prev/'return'/image, tx['baseline']['uImage'])==back, 'return')
    forward = read(prev/'forward'/image, tx['uImage'])
    check(len(forward)==tx['image_B'] and
          hr['transition'](forward,back,ram,dtb)==[tx['forward_prefix'],tx['return_prefix']], 'NOR')
    check(sha(forward[64:-len(dtb)])==tx['artifacts']['obj/arch/arm/boot/zImage'], 'zImage')
    out.mkdir(mode=0o700,parents=True)
    for name, body, pin in [('forward',forward,tx['forward']),('return',back,tx['rollback'])]:
        read(prev/name/'SHA256SUMS',pin)
        check(hr['PAIR']['emit'](out/name,body,ram)==pin, name)
        hr['KIT']['rescue_pair'](out/name,9<<20)
    details['files'].update(meta['files'])
    tx.update(p1=P1,return_p1=P1,p1_details=details,
              rebase=dict(base=BASE,original=TX,p1_manifest=META,
                          original_p1=tx['p1'],original_return_p1=tx['return_p1'],
                          module_dep=sha(get(p1,dep)),script=SCRIPT,usb_write=False,
                          rootfs_write=False,device_authorized=False))
    raw = (json.dumps(tx,sort_keys=True,indent=2)+'\n').encode()
    (out/'diag.json').write_bytes(raw)
    print(sha(raw))


if __name__=='__main__':
    os.umask(0o077)
    os.environ.update(LC_ALL='C', TZ='UTC')
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ('repo','lab','out'):
        parser.add_argument(key,type=Path)
    args=parser.parse_args()
    package(args.repo,args.lab,args.out)
