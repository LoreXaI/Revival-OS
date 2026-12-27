#!/usr/bin/env python3
"""Reproduce the two offline images from pinned regular files. Never mount or flash."""
import argparse
import datetime
import gzip
from hashlib import sha256
import os
from pathlib import Path
import re
import shutil
import subprocess as sp
import tempfile
import zlib

SRC = Path(__file__).resolve().parents[2] / 'buildroot/full-system'
EXT4 = 'lib/modules/6.12.119-lcd-lab-revival-direct-services/kernel/fs/ext4/ext4.ko'
P4 = 'a9cf1df48ca2af6a825d6978c428bae9782f5e3a16b74cbb183eabb4be098b21'
BASE = '8c0fe2a5822c8911756de5d0f048e3ca6d54ffce3737d01d7be2ed55da460f9a'
MODULE = 'bb83c1c65ca43caaa930206fa53558539f88d9eb3cc4db311fcdf47e1a9c1672'
RAM = '217a04359f43607524f885fec439ab102dbcc9854ce5780844b66fe95ff0a86b'
INTERMEDIATE = 'ce2e34648103a833aaf2be1463cbe8a0cfcd77cc214bb5f3bfa734b6a6977ecf'
FINAL = '5bec08e69cad18944475978bb5659edbe7901f2f9f8ba8b64266087f457bed9d'
CARRIER = 'etc/revival/network-carrier'
STORAGE = [EXT4, 'usr/libexec/revival/storage-protection']
NETWORK = ['sbin/firstboot-network', 'etc/revival/network-event', 'usr/libexec/revival/network-native',
           'etc/init.d/S40revival-network', 'usr/sbin/revival-smb-read-only',
           'usr/sbin/revival-nfs-read-only', 'usr/lib/revival/service-recovery.sh',
           'usr/sbin/revival-storage-health', 'usr/sbin/revival-storage-health-c',
           'usr/libexec/revival/health-compat.sh', CARRIER]


def verify(p, pin):
    if not p.is_file() or p.is_symlink() or sha256(p.read_bytes()).hexdigest() != pin:
        raise ValueError(f'Unexpected input or output {p}')


def rescue(original, module, dest):
    # Only for the exact H3 newc archive. Keep the header and replace its size.
    raw = zlib.decompress(original.read_bytes(), 31)
    name = EXT4.encode() + b'\0'
    offset = raw.index(name) - 110
    if raw.count(name) != 1 or raw[offset:offset+6] != b'070701':
        raise ValueError('ext4 cpio entry')
    start = (offset + 110 + len(name) + 3) & ~3
    field = offset + 54
    size = int(raw[field:field+8], 16)
    data = module.read_bytes()
    blob = raw[:field] + b'%08X' % len(data) + raw[field+8:start]
    blob += data + bytes(-len(data) % 4) + raw[(start+size+3) & ~3:]
    blob = blob.rstrip(b'\0') + b'\0'
    image = gzip.compress(blob + bytes(-len(blob) % 512), mtime=0)
    dest.write_bytes(image.ljust(9 << 20, b'\0'))
    verify(dest, RAM)


def overlay(image, work, paths, pin):
    verify(image, P4 if pin == INTERMEDIATE else INTERMEDIATE)
    # All debugfs arguments inside the command file are fixed relative paths.
    commands = []
    for path in paths:
        ref = 'etc/revival/network-common' if path == CARRIER else path
        raw = sp.check_output(['debugfs', '-R', 'stat /'+ref, image], stderr=sp.PIPE)
        mode = re.search(rb'Type: regular\s+Mode:\s+(0[0-7]{3})', raw)[1].decode()
        stamps = re.findall(rb'^\s*(\w+time): (0x[0-9a-f]{8}):([0-9a-f]{8}) -- ', raw, re.M)
        if len(stamps) != 4:
            raise ValueError(path)
        if path != CARRIER:
            commands.append(f'rm /{path}')
        commands += [f'write {path} /{path}', f'set_inode_field /{path} mode 010{mode}']
        for field, stamp, extra in stamps:
            prefix = f'set_inode_field /{path} {field.decode()}'
            commands += [prefix+' '+stamp.decode(), prefix+'_extra 0x'+extra.decode()]
    header = sp.check_output(['dumpe2fs', '-h', image], stderr=sp.PIPE, text=True)
    date = re.search(r'^Last write time:\s*(.+)$', header, re.M)[1]
    epoch = datetime.datetime.strptime(date, '%a %b %d %H:%M:%S %Y').replace(tzinfo=datetime.timezone.utc)
    env = dict(os.environ, E2FSPROGS_FAKE_TIME=str(int(epoch.timestamp())))
    cmd = work/'commands'
    cmd.write_text('\n'.join(commands)+'\n')
    proc = sp.run(['debugfs', '-w', '-f', cmd, image], cwd=work, env=env, capture_output=True, check=True)
    if len(proc.stderr.splitlines()) != 1:
        raise RuntimeError(proc.stderr)
    sp.run(['e2fsck', '-fn', image], check=True, stdout=sp.DEVNULL)
    verify(image, pin)


def compose(args):
    verify(args.p4, P4)
    verify(args.rootfs, BASE)
    module = args.build/'modules'/EXT4
    verify(module, MODULE)
    dest = args.output.resolve()
    dest.mkdir(mode=0o700)
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        stage = Path(tmp)
        os.environ['TMPDIR'] = tmp
        cc = os.environ['CROSS_COMPILE'] + 'gcc'
        for setup in ('install-storage-health.sh', 'storage-protection/install-storage-protection.sh'):
            sp.run(['sh', SRC/setup, stage, cc], check=True)
        sp.run(['sh', SRC/'install-network.sh', stage], check=True)
        for path in NETWORK[4:7]:
            shutil.copyfile(SRC/Path(path).name, stage/path)
        (stage/EXT4).parent.mkdir(parents=True)
        shutil.copyfile(module, stage/EXT4)
        rescue(args.rootfs, stage/EXT4, stage/'RootFS1-stock.bin')
        image = stage/'P4.ext4'
        shutil.copyfile(args.p4, image)
        overlay(image, stage, STORAGE, INTERMEDIATE)
        overlay(image, stage, NETWORK, FINAL)
        for output in (image, stage/'RootFS1-stock.bin'):
            output.rename(dest/output.name)
            print(sha256((dest/output.name).read_bytes()).hexdigest(), output.name)


if __name__ == '__main__':
    os.umask(0o077)
    os.environ.update(LC_ALL='C', TZ='UTC')
    parser = argparse.ArgumentParser()
    for arg in ('p4', 'rootfs', 'build', 'output'):
        parser.add_argument(arg, type=Path)
    compose(parser.parse_args())
