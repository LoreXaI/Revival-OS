# SPDX-License-Identifier: GPL-3.0-or-later
"""Validate the public N256 / OPT03 crossover. No device I/O."""
import argparse
import hashlib
import json
from pathlib import Path


OLD = '809b8018ee4db24978fd29785d406a3a7aa28e249a14ac40bc869cf8461d8e90'
NEW = '15f48fd49a89dfb23cb63842d48baa8e7992582166728f0e5dec9fc5e81bdbfa'
WRITER = '1d6514b53b8e23748d2cee9d1d7012b3ff384ce6717c321dfb8015f2a2a9e975'
INVENTORY = 'ec3afccc01d5f4b5026de8c5309c138bb8fd6e13c14fb24a40b7852ba8067eb2'
INSTALLED = {'etc/init.d/S58revival-supervise', 'usr/sbin/revival-supervise',
             'usr/libexec/revival/supervise-native'}
CHANGES = {
    '/usr/libexec/revival/chassis/qcontrol-lcd': 'e2731b9f3574f2e6c2c0ed65846bb2aeffb268e14544af76cb65277060360c4c',
    '/usr/libexec/revival/chassis/a125-monitor.lua': 'ea344440d3d8c7dcb5e02343a0783447cfbd1a1aa8a3f3ace2b323f014db7895',
    '/usr/sbin/revival-supervise': 'a0c0b1e9a2edd296b673aee5dd1609d2af6222e4841db2ebb5a764c0c0ac903a',
    '/usr/libexec/revival/supervise-native': '78cc266fba8afdd201ae1991eaef9ffceff3baaf388206ec58080b4488a1e2eb',
}


def check(condition, category):
    if not condition:
        raise ValueError(category)


def verify(d):
    b = d['build']
    check(d['p1'] == b['p1_sha256'] == NEW and
          d['source'] == d['rollback'] == b['reconstructed_rollback_sha256'] == OLD, 'pair')
    check(b['size'] == 128 * 1024**2 and b['smb_manifest_entries'] == 8 and
          b['e2fsck'] and b['locked_shell_check'] and b['static_arm'] and b['trace'] is False,
          'root format or workers')
    a, z = d['source_files'], d['files']
    check(d['source_absent'] == ['/usr/libexec/revival/supervise-native'] and
          set(z) - set(a) == set(d['source_absent']) and not set(a) - set(z) and
          sorted(CHANGES) == d['changed_files'], 'path set')
    check({path: pin for path, pin in z.items() if a.get(path) != pin} == CHANGES, 'changed inputs')
    inv = {k: d[k] for k in ('kernel', 'modules', 'fdt', 'source_files', 'files', 'base_commit')}
    packed = json.dumps(inv, sort_keys=True, separators=(',', ':')).encode()
    check(hashlib.sha256(packed).hexdigest() == INVENTORY, 'H3 and root inventory')
    check((b['changed_blocks_count'], b['added_blocks'], b['free_blocks'], b['free_inodes'])
          == (402, 125, 2970, 31131), 'ext4 allocation')
    host = d['production']
    guest = host['guest']
    check(set(host['files']) == INSTALLED and
          all(z['/' + name] == pin for name, pin in host['files'].items()) and
          guest['native'] and guest['shell'] and guest['p1'] == NEW, 'boot test')
    tests = d['trials']
    check(tests['source'] == OLD and tests['candidate'] == NEW and
          tests['restored_blocks'] == b['changed_blocks_count'] and tests['original_bytes_recovered']
          and tests['e2fsck'] and sorted(tests['tampering_rejected']) == sorted([
              'superblock', 'group', 'bitmap', 'owner-mode', 'entry', 'LCD', 'Lua',
              'launcher', 'native', 'free', 'N256']), 'rollback')
    both = d['roundtrips']
    check(len(both) == 2 and both[0]['console'] != both[1]['console'], 'two guest runs')
    for guest, expected in zip(both, [[OLD, NEW, OLD], [NEW, OLD, NEW]], strict=True):
        check(guest['route'] == expected and guest['writer'] == WRITER and
              guest['verified_writes'] == guest['rejected_mounted_p2'] == 2 and
              guest['rejected_ed25519'] == 1 and guest['signed_for_device'] is False and
              guest['verdict'].endswith('rolled back by ARM926 rescue, with identical p2 and GPT'),
              'rescue')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('record', type=Path)
    parser.add_argument('--files', nargs=2, type=Path, metavar=('N256', 'OPT03'))
    args = parser.parse_args()
    verify(json.loads(args.record.read_bytes()))
    if args.files:
        for path, pin in zip(args.files, [OLD, NEW], strict=True):
            check(path.is_file() and not path.is_symlink() and path.stat().st_size == 128 * 1024**2,
                  'regular image file')
            with path.open('rb') as src:
                check(hashlib.file_digest(src, 'sha256').hexdigest() == pin, 'root digest')
    print('OPT03 guest records consistent, both directions')
