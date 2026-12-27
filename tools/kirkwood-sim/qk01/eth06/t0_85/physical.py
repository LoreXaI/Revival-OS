# SPDX-License-Identifier: GPL-3.0-or-later
"""Read the preserved physical receipts, without publishing any device identities."""
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

from . import boot, history, kit
from ..turn.audit import check_pins
from .history import require


def digest(b):
    return sha256(b).hexdigest()


def regular(path):
    require(path.is_file() and not path.is_symlink(), 'archive file')
    return path.read_bytes()


def sealed(folder, expected):
    manifest = regular(folder/'SHA256SUMS')
    require(digest(manifest) == expected, 'private seal')
    entries = {}
    for line in manifest.decode().splitlines():
        pin, name = line.split('  ', 1)
        path = folder/name
        require(name not in entries and path.resolve().is_relative_to(folder.resolve())
                and digest(regular(path)) == pin, 'archive member')
        entries[name] = pin
    return entries


def verify_write(before, after, kernel, root, direction):
    """Review both programmed windows, as well as every byte outside them."""
    windows = boot.loader(before)
    boot.direct(windows, kernel, root, direction)
    require(len(before) == len(after) == 16 << 20, 'NOR length')
    require(after[:0x200000] == before[:0x200000] and
            after[0x3c0000:0x400000] == before[0x3c0000:0x400000] and
            after[0xd00000:] == before[0xd00000:], 'protected extent')
    require(after[0x200000:0x3c0000] == kernel.ljust(0x1c0000, b'\0') and
            after[0x400000:0xd00000] == root, 'programmed windows')
    return dict(direction=direction, protected_bytes_equal=True, kernel_padding_B=0x1c0000-len(kernel),
                kernel_sha256=digest(kernel), rootfs1_sha256=digest(root))


def nor(folder, archive, kit_dir, direction):
    """Only for sealed sessions. No attempt to reconstruct a pre-vendor image."""
    session, = folder.glob('qts-live-*')
    require(session.is_dir() and not session.is_symlink(), 'archived QTS session')
    initial = history.pair(session, 'nor-first.bin', 'nor-second.bin')
    final = history.pair(session, 'pair-read1.bin', 'pair-read2.bin')
    rc = history.pair(archive, 'nor-rc11-read1.bin', 'nor-rc11-read2.bin')
    ref = history.REGION
    require(initial[:ref.start] == rc[:ref.start], 'loader/environment')
    config = history.summary(rc[ref], [initial[ref]])
    vendor = history.read(archive/'F_TS-419P+_20130611-1.1.10.img')
    require(initial[ref.stop:] == vendor[ref.stop:], 'QTS distribution')
    target = kit_dir/('pair-'+direction)
    result = verify_write(initial, final, regular(target/'revival-direct.uImage'),
                          regular(target/'RootFS1-stock.bin'), direction)
    recorded = json.loads(regular(folder/'program-verified.json'))
    require(recorded['confirmed'] is True and recorded['two_readbacks_match'] is True
            and recorded['nor_sha256'] == digest(final) and recorded['direction'] == direction,
            'physical readbacks')
    return dict(result, paired_reads_before=2, paired_readbacks_after=2,
                config_against_rc11=config, pre_vendor_image_available=False,
                qts_manifest_sha256=digest(regular(folder/'SHA256SUMS')))


def startup(root, archive):
    root, archive = Path(root), Path(archive)
    files = root/'vendor85'/'qts-forward'
    target = root/'t0-85'
    pins = kit.extract(target)['p1_sha256']
    custody = root/'usb-custody85'
    sealed(custody, '86ec171be6f1067fde3309ed26989b40e895855e39137e888a986cb9514b627c')
    sealed(files, '72007c88e2130ad76b5893f8ff1c5e59af5d268355e472cb64de6d770486bc81')
    raw = regular(custody/'backup-receipt.json')
    require(digest(raw) == '5627170b12f1b01c157f871917db62003ef2c65e49dc7ba8b0b028e79b3e4a76',
            'custody receipt')
    u = json.loads(raw)
    require(u['p1_sha256'] == pins['return'] and u['usb_direct_readbacks'] == 2 and
            u['external_reread'] is True and u['gpt_verified'] is True and
            u['e2fsck'] == 'p1 and p2 PASS' and u['source_p4_safe_shutdown'] is True,
            'external copy')

    def dtb(direction):
        data = regular(target/('pair-'+direction)/'revival-direct.uImage')
        require(digest(data) == boot.IMAGES[direction][0], 'image')
        z = data[64:]
        return z[int.from_bytes(z[44:48], 'little')-int.from_bytes(z[40:44], 'little'):]

    changes = check_pins(dtb('return'), dtb('forward'))
    raid, = files.glob('attestation-raid-*.json')
    sources = {key: regular(f) for key, f in (
        ('rescue', files/'rescue85.txt'), ('usb', files/'usb-diskless85.txt'),
        ('raid', raid), ('diagnostics', files/'diagnostics85.txt'),
        ('raid_script', files.parent/'raid85.sh'), ('diagnostics_script', files.parent/'diagnostics85.sh'))}
    r = json.loads(sources['raid'])
    require(r['rc'] == 0 and r['result'] == 'verified' and r['end_pc_ns'] > r['start_pc_ns']
            and r['script_sha256'] == digest(sources['raid_script']), 'RAID script binding')
    rescue, usb, mounted = sources['rescue'].decode(), sources['usb'].decode(), r['stdout']
    require(rescue.startswith('rescue85 ram=rootfs ge0=up ') and
            'storage diskless pci7042=4 soc=2 edma=off' in usb, 'initial boots')
    note = 'kernel_notes=e9d5384914f90e6e54c5225b41eee32c80399450048d6d557ca99d18c2fd3e25'
    require(all(note in text for text in (rescue, usb, mounted)), 'running kernel')
    for text in (usb, mounted):
        require('usb-root-ro p1='+pins['forward'][:8]+' p2=bound ext4-forced-shutdown=0/0' in text
                and 'ethernet ge0=1000 ge1=enumerated t0-f25-abi=present' in text, 'runtime')
    ids = [re.findall(r'BOOT85_VERIFIED boot_sha256=([0-9a-f]{64}) ', text)
           for text in (usb, mounted)]
    require(all(len(i) == 1 for i in ids) and ids[0] != ids[1], 'distinct USB boots')
    # The script emits a legacy "diskless" controller label on both boots.
    require('raid-presence md0=yes sync=idle degraded=0' in mounted and
            'raid-health healthy-owned-rw ext4-forced-shutdown=0 protection=fresh services=running'
            in mounted, 'live volume')
    require(sources['diagnostics'].decode().splitlines() == [
        'sata-01b active dtb pins 15 16 and phandle pair verified',
        't0-f25 procfs four read-only banks verified', 'edma off inactive_ports 6'],
        'live diagnostics')
    return dict(schema='eth06-physical-startup-85-v1', physical=True,
                custody=dict(bytes=u['bytes'], direct_reads=2, external_reread=True,
                             gpt_verified=True, fsck=u['e2fsck'], data_raid_copied=u['data_raid_copied'],
                             receipt_sha256=digest(raw)),
                forward=nor(files, archive, target, 'forward'), p1_sha256=pins,
                boots=['RAM rescue','USB without SATA','USB with RAID1'],
                observed=dict(dtb_property_delta_static=changes, sata_active_pins=[15,16],
                              edma_inactive_ports=6, readonly_exports=4, ge0_Mbit_s=1000,
                              ge1_enumerated=True, md0='idle, healthy, RW', forced_shutdown=0),
                private_artifacts_sha256={k:digest(v) for k,v in sources.items()},
                scope='boot and interface presence only', return_verified=None, fit_allowed=False)


if __name__ == '__main__':
    print(json.dumps(startup(*sys.argv[1:]), indent=2, sort_keys=True))
