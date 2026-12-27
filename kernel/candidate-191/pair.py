#!/usr/bin/env python3
"""Verify the repeated builds and package only private copies. No device I/O."""
import argparse
from contextlib import redirect_stdout
import sys
from hashlib import sha256
import json
from pathlib import Path
import runpy
import zlib

ROOT = Path(__file__).resolve().parents[2]
KIT = runpy.run_path(str(ROOT / 'kit/preflight-nor.py'))
NOR = KIT['NOR']
BOOT = Path('obj/arch/arm/boot')
KERNEL, INIT = KIT['KERNEL_NAME'], KIT['ROOTFS_NAME']


def require(condition, label):
    if not condition:
        raise ValueError(label)


def digest(blob):
    return sha256(blob).hexdigest()


def read(path, pin=None):
    require(path.is_file() and not path.is_symlink(), path.name)
    raw = path.read_bytes()
    require(pin is None or digest(raw) == pin, 'unexpected '+path.name)
    return raw


def modules(build):
    roots = list((build/'modules/lib/modules').glob('*/kernel'))
    require(len(roots) == 1, 'release')
    return {str(p.relative_to(roots[0])): digest(read(p)) for p in roots[0].rglob('*.ko')}


def emit(path, image, ram):
    path.mkdir(mode=0o700)
    for leaf, content in ((KERNEL, image), (INIT, ram)):
        (path/leaf).write_bytes(content)
    sums = f'{digest(image)}  {KERNEL}\n{digest(ram)}  {INIT}\n'
    (path/'SHA256SUMS').write_text(sums)
    KIT['rescue_pair'](path, 9 << 20)
    return digest(sums.encode())


def build(args):
    control, a, b = args.control, args.first, args.second
    old = read(args.h3/KERNEL, '180279fab746aa9adb491fd4dc784abf2aa5590e24dbe06dda0d8d420d2a2b6c')
    oldram = read(args.h3/INIT, '8c0fe2a5822c8911756de5d0f048e3ca6d54ffce3737d01d7be2ed55da460f9a')
    read(control/BOOT/'zImage', '2f75e1e13ab658aad9e11211d98b3ce45f85730a00e8546495d586c24a38e50f')
    for source in (control, a, b):
        read(source/'obj/.config', 'e6f1dd0846f208efe38330dc95c6bc0ce3b46c450e68a847b108ae424d547d06')
        read(source/'obj/Module.symvers', 'daf240c89b4283916ac8cb6ac37858da63297f35cbfb91575d5b1247d50cf9fb')
    artifacts = {}
    for rel in ('notes', 'obj/System.map', 'obj/vmlinux', BOOT/'compressed/vmlinux', BOOT/'zImage',
                'obj/drivers/net/ethernet/marvell/mv643xx_eth.o'):
        artifacts[str(rel)] = digest(read(a/rel))
        read(b/rel, artifacts[str(rel)])
    read(a/'obj/drivers/net/ethernet/marvell/mv643xx_eth.o',
         '79f6b2c8f1a6ebfa4f5f5271e4883ca299e98e55cad23974e5f7a053e36fb292')
    z = read(a/BOOT/'zImage', 'a94678e0d7991f0738a6539902b8519e9b1a46e7880d5a50ca7a2c4e23146530')
    m, ref = modules(a), modules(control)
    require(m == modules(b) and m.keys() == ref.keys() and len(m) == 50, 'module list')
    require([k for k in m if m[k] != ref[k]] == ['fs/ext4/ext4.ko'] and
            m['fs/ext4/ext4.ko'] == 'bb83c1c65ca43caaa930206fa53558539f88d9eb3cc4db311fcdf47e1a9c1672',
            'module delta')
    dtb = read(args.dtb, '5864b79f62f17c212a2459d99eed70e85aee853463e56a6f064c7c7d67e96c9a')
    ram = read(args.rootfs, '217a04359f43607524f885fec439ab102dbcc9854ce5780844b66fe95ff0a86b')
    body = z + dtb
    offset = NOR['check_dtb'](body, dtb)
    resident = NOR['check_decompression'](body, offset, a/'obj/vmlinux', a/BOOT/'compressed/vmlinux')
    pack = runpy.run_path(str(ROOT/'buildroot/full-system/direct-rootfs1/pack.py'))
    require(0x8000 + resident < pack['ROOTFS1_RAM'], 'RAM overlap')
    image = NOR['legacy'](body, 2, 0, NOR['Z_ENTRY'], b'Revival 1.91 H3 NAPI 01B')
    require(NOR['payload'](image, 2, 0) == (body, NOR['Z_ENTRY'], NOR['Z_ENTRY']), 'CRC')
    inflator = zlib.decompressobj(31)
    inflator.decompress(ram)
    args.output.mkdir(mode=0o700)
    forward = emit(args.output/'pair-forward', image, ram)
    rollback = emit(args.output/'pair-return', old, oldram)
    return dict(schema=1, physical=False, artifacts=artifacts, modules_compared=len(m),
                ext4=m['fs/ext4/ext4.ko'], dtb=digest(dtb), resident_B=resident,
                uImage=digest(image), image_B=len(image), prefix_free_B=KIT['KERNEL_PREFIX']-len(image),
                rootfs=digest(ram), rootfs_free_B=len(inflator.unused_data),
                forward=forward, rollback=rollback)


if __name__ == '__main__':
    cli = argparse.ArgumentParser()
    for arg in ('control', 'first', 'second', 'h3', 'dtb', 'rootfs', 'output'):
        cli.add_argument(arg, type=Path)
    with redirect_stdout(sys.stderr):
        result = build(cli.parse_args())
    print(json.dumps(result, sort_keys=True, indent=2))
