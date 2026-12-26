# SPDX-License-Identifier: GPL-3.0-or-later
"""Stock loader copy windows and the Revival direct-initramfs contract, offline."""
from hashlib import sha256
import json
import lzma
from pathlib import Path
import runpy
import sys
import zlib

from .history import pair, require

NOR = runpy.run_path(str(Path(__file__).resolve().parents[5]/'recovery/nor-lab/simulate.py'))
IMAGES = {
    'forward': ('b09d179856270e6fe3f5a0f0f5a61a65ff49dc204ccf81ea6b94381294f7f59e',
                'dda59140802c4800e31607816ab747d0bf07b88217c3705b92b6e8a4c0566b46'),
    'return': ('180279fab746aa9adb491fd4dc784abf2aa5590e24dbe06dda0d8d420d2a2b6c',
               '8c0fe2a5822c8911756de5d0f048e3ca6d54ffce3737d01d7be2ed55da460f9a'),
}


def loader(archived):
    # Reuse the NOR lab CRC and environment parser. No replay of shell commands.
    commands = [s.split() for s in NOR['env'](archived)['bootcmd'].split(';')]
    require([cmd[0] for cmd in commands] == ['uart1', 'cp.l', 'cp.l', 'bootm'],
            'different boot path')
    geometry = [[int(v, 16) for v in cmd[1:]] for cmd in commands[1:]]
    require(geometry == [[0xf8200000, 0x800000, 0x80000],
                         [0xf8400000, 0xa00000, 0x240000], [0x800000]],
            'different copy windows')
    return dict(kernel_copy_B=4*geometry[0][2], root_copy_B=4*geometry[1][2],
                usb_before_kernel=False, tftp_before_kernel=False,
                scope='archived bootcmd only')


def direct(windows, kernel, root, profile):
    for blob, pin in zip((kernel, root), IMAGES[profile], strict=True):
        require(sha256(blob).hexdigest() == pin, 'image mismatch')
    k, load, entry = NOR['payload'](kernel, 2, 0)
    require(load == entry == 0x4000000 and len(k)+64 == len(kernel)
            and len(kernel) <= windows['kernel_copy_B']-NOR['SECTOR'], 'kernel bounds')
    dtb = k[int.from_bytes(k[44:48], 'little')-int.from_bytes(k[40:44], 'little'):]
    end = NOR['check_dtb'](k, dtb)
    start = k.index(b'\xfd7zXZ\x00\x00\x01', 0, end)
    codec = lzma.LZMADecompressor()
    image = codec.decompress(k[start:end], max_length=16 << 20)
    require(codec.eof and
            b'console=ttynull rdinit=/init initrd=0xa00000,0x900000 panic=0' in image,
            'embedded direct boot argument')
    expected = profile == 'forward'
    require(all((field in image) == expected
                for field in (b't0_capture', b'f25_capture', b'f25_sizes', b'mv_f25')),
            'diagnostic strings')
    stream = zlib.decompressobj(31)
    init = stream.decompress(root, (32 << 20)+1)
    require(len(root) == windows['root_copy_B'] and stream.eof and not any(stream.unused_data)
            and len(init) <= 32 << 20 and init.startswith(b'070701'), 'direct CPIO')
    return dict(kernel_B=len(kernel), dtb_sha256=sha256(dtb).hexdigest(),
                static_probe_strings=expected, initramfs_B=len(init),
                root_margin_B=len(stream.unused_data), executed=False)


def inspect(root, kit):
    raw = pair(Path(root), 'nor-rc11-read1.bin', 'nor-rc11-read2.bin')
    windows = loader(raw)
    reports = {}
    for profile in IMAGES:
        d = Path(kit)/('pair-'+profile)
        files = [d/n for n in ('revival-direct.uImage', 'RootFS1-stock.bin')]
        require(all(p.is_file() and not p.is_symlink() for p in files), 'regular pair')
        reports[profile] = direct(windows, *(p.read_bytes() for p in files), profile)
    return dict(schema='eth06-direct-85-v1', loader=windows, pairs=reports,
                scope='static layout only', physical_authorization=False)


if __name__ == '__main__':
    print(json.dumps(inspect(*sys.argv[1:]), indent=2, sort_keys=True))
