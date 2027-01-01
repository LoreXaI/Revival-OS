#!/usr/bin/env python3
"""Replay the installed USB gate with synthetic SMART journals. No keys, writer or physical media."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import socket
import shutil
import subprocess as sp
import tempfile
import zlib

import pexpect

HERE = Path(__file__).resolve().parent
M = 1024**2
BASE = 'bfbc1f3f0bfc10fc9ff207bb485934a61af4394a116b252335ed2ffcb13caebe'
PROTECT = '14b5581bea0d399d727119bcaa5658b8a63861f5108f1716288cfec29cef37da'
COMBINED = '464d73db847e8dc7cf052d7cfb195f2ac49827eff6c28b15b79bf20a881fdd4a'
ROOT = '217a04359f43607524f885fec439ab102dbcc9854ce5780844b66fe95ff0a86b'
KERNEL = '4e87cb81859f48581c16f26da2f5654c82ee847c09e88e6bcf1d925ff9617f2d'
TEST = '3477c020b3a375076084041d998a6aa62b3d3459d37197938dbb914093a450ed'


def need(value, message):
    if not value:
        raise ValueError(message)


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def pin(path, expected):
    need(path.is_file() and sha(path) == expected, str(path))
    return path


def prepare(rootfs, gen, work):
    # Reuse the installed scripts. Stop the actual rescue loop after one
    # request. Built-in USB drivers replace Kirkwood's module loader.
    raw = zlib.decompress(rootfs.read_bytes(), 31)
    pos = 0
    scripts = {}
    while True:
        need(raw[pos:pos+6] == b'070701', 'newc')
        size = int(raw[pos+54:pos+62], 16)
        n = int(raw[pos+94:pos+102], 16)
        name = raw[pos+110:pos+109+n].decode('ascii')
        if name == 'TRAILER!!!':
            break
        pos = (pos+110+n+3) & ~3
        if name in ('sbin/revival-usb-root', 'sbin/revival-usb-maintenance'):
            scripts[name] = raw[pos:pos+size].decode('ascii')
        pos = (pos+size+3) & ~3
    root = scripts['sbin/revival-usb-root']
    for old, new in [('/sbin/revival-modules usb-root || return 1', ':'),
                     ('"$bb" sleep 10', ':'),
                     ('exec "$bb" switch_root -c /dev/console /newroot /sbin/init', 'fail switch'),
                     ('"$bb" sleep 1', 'return 0')]:
        need(root.count(old) == 1, old)
        root = root.replace(old, new)
    (work/'root').write_text(root)
    worker = scripts['sbin/revival-usb-maintenance']
    need(worker.count('tool() {') == 1, 'tool boundary')
    (work/'worker').write_text(worker.replace('tool() {', r'''tool() {
    if [ -f /run/lab-stub ]; then
        printf '%s\n' "LAB_STUB $1"
        case "$1" in stage|rollback) return 0 ;; *) return 1 ;; esac
    fi
    printf '%s\n' "LAB_REAL $1 $2"'''))
    listing = work/'extra.list'
    listing.write_text(f"""file /lab-init {HERE/'rescue-turn.sh'} 0755 0 0
file /lab-root {work/'root'} 0600 0 0
file /sbin/revival-usb-maintenance {work/'worker'} 0755 0 0
file /lab-case {work/'case'} 0600 0 0
""")
    # Keep stock bytes before the lab overlay. Strip NOR padding.
    original = gzip.compress(raw, compresslevel=1, mtime=0)

    def archive(case):
        (work/'case').write_text(case+'\n')
        extra = sp.check_output([gen, '-t', '0', listing])
        target = work/'init.gz'
        target.write_bytes(original + gzip.compress(extra, mtime=0))
        return target
    return archive


def boot(qemu, kernel, dtb, hotplug, archive, disk, case, log):
    sock = disk.parent/'qmp'
    sock.unlink(missing_ok=True)
    args = ['-M', 'versatilepb', '-cpu', 'arm926', '-m', '256', '-nographic', '-no-reboot',
            '-monitor', 'none', '-audio', 'none', '-nic', 'none', '-kernel', str(kernel),
            '-dtb', str(dtb), '-initrd', str(archive), '-append',
            'console=ttyAMA0 rdinit=/lab-init rootfstype=ramfs panic=-1',
            '-qmp', f'unix:{sock},server=on,wait=off', '-device', 'usb-ehci,id=usb',
            '-drive', f'file={disk},format=raw,if=none,id=target']
    with log.open('x') as out:
        vm = pexpect.spawn(str(qemu), args, encoding='utf-8', codec_errors='replace', timeout=60)
        vm.logfile_read = out
        try:
            vm.expect_exact('LAB_READY')
            hotplug(sock, 'target')
            vm.expect('LAB_END '+case+r' [0-9a-f-]{36}')
            with socket.socket(socket.AF_UNIX) as control:
                control.settimeout(10)
                control.connect(str(sock))
                with control.makefile('rwb') as stream:
                    need('QMP' in json.loads(stream.readline()), 'QMP')
                    for op in ('qmp_capabilities', 'quit'):
                        stream.write(json.dumps({'execute': op}).encode()+b'\n')
                        stream.flush()
                        while True:
                            result = json.loads(stream.readline())
                            if 'event' not in result:
                                need('return' in result, 'quit')
                                break
            vm.expect(pexpect.EOF)
        finally:
            vm.close(force=True)
    text = log.read_text()
    need(vm.exitstatus == 0 and not re.search(r'LAB_REJECT|USB_ROOT_SWITCH|Kernel panic|BUG:|Oops:', text), case)
    need(text.index('REVIVAL_USB_ROOT_RESCUE retained') < text.index('LAB_READY'), 'cold rescue')
    records = re.findall('LAB_RECORDS (\\w+)', text)
    need(records == {'invalid': ['held'], 'held': ['held', 'restored', 'restored']}.get(case, ['clear']), records)
    if case == 'invalid':
        need('LAB_STUB' not in text and 'attempting-rollback' in text and
             re.findall(r'LAB_REAL stage (\w+)', text) == ['install', 'rollback'], 'invalid bundle')
    elif case == 'held':
        need('LAB_CLEAR_BUT_VETO' in text and 'LAB_AUTO_RC0_BUT_VETO' in text and
             re.findall(r'LAB_STUB (\w+)', text) == ['stage','rollback','stage','install','stage','rollback'],
             'rollback status')
    else:
        need('LAB_REAL' not in text and 'LAB_STUB' not in text, 'unexpected operation')
    boot_id, = re.findall('LAB_END '+case+r' ([0-9a-f-]{36})', text)
    return dict(boot=boot_id, records=records, console=sha(log), archive=sha(archive))


def journal(path, row):
    def debug(cmd):
        p = sp.run(['debugfs','-R',cmd,path], check=True, capture_output=True)
        need(p.stderr.count(b'\n') == 1, p.stderr)
        return p.stdout
    sp.run(['e2fsck', '-fn', path], check=True, capture_output=True)
    records = {}
    for directory in ('/', '/storage-maintenance-journal/'):
        for line in debug('ls -p '+directory).decode().splitlines():
            if not line:
                continue
            _, inode, mode, owner, group, name, size, _ = line.split('/')
            if name in ('.','..') or (directory == '/' and name not in
                                     ('storage-maintenance', 'fixture-starts', 'storage-maintenance-journal')):
                continue
            isdir = directory == '/' and name == 'storage-maintenance-journal'
            need(re.fullmatch('[a-z0-9-]+', name) and owner == group == '0' and
                 mode == ('040700' if isdir else '100600'), name)
            if isdir:
                continue
            data = debug('cat '+directory+name)
            need(len(data) == int(size) and name not in records, name)
            records[name] = data
    need('storage-maintenance' in records and
         records['fixture-starts'].decode().splitlines() == row['starts'], 'starts')
    for key, value in row['journal'].items():
        name = key+'-smart-long'
        need(records[name].decode() == value+'\n' if value else name not in records, key)
    items = {name: hashlib.sha256(data).hexdigest() for name,data in records.items()}
    return hashlib.sha256(json.dumps(items, sort_keys=True).encode()).hexdigest()


def outside(disk):
    with disk.open('rb') as f:
        h = hashlib.sha256(f.read(129*M))
        f.seek(153*M)
        while chunk := f.read(M):
            h.update(chunk)
    return h.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('lab', type=Path, help='out directory')
    parser.add_argument('migration', type=Path)
    parser.add_argument('output', type=Path)
    a = parser.parse_args()
    need(__debug__, 'run with assertions')
    os.umask(0o077)
    lab, src, dest = [x.resolve() for x in (a.lab, a.migration, a.output)]
    fs = lab/'worktrees/raid1-opt-02/buildroot/full-system'
    fixture = pin(fs/'test-usb-release-rescue-qemu.py', TEST)
    pin(fs/'test-release-qemu.py','47cbfdf1a3e382a22294da19d0af6b27f57834c55dad7dc920995b6ab9bcac21')
    harness = runpy.run_path(str(fixture))
    results = lab/'lab-results'
    c = results/'smart-final-01/c'
    files = {BASE: pin(results/'raid1-bbl-02/a/v2/candidate.ext4', BASE),
             PROTECT: pin(c/'pause-8/candidate.ext4', PROTECT),
             COMBINED: pin(c/'combined-8/candidate.ext4', COMBINED)}
    root = pin(results/'eth-06/a/napi96/kit/pair-forward/RootFS1-stock.bin', ROOT)
    qemu = pin(lab/'legacy-compat/out/revival-smb-state-final.aoC5wNtE/qemu-system-arm',
               '1b1bc4619af201162eae68483251c2f7c3b875218cdb270b296a9982f8decd49')
    dtb = pin(lab/'legacy-compat/out/phase5-services-qemu/versatile-pb.dtb',
              'c206bc0262f5573d19b640473b989c6b72a35b3171c70ff33add562e951cd216')
    kernel = pin(lab/'update-tests/qemu/arch/arm/boot/zImage', KERNEL)
    report = json.loads((src/'report.json').read_text())
    runpy.run_path(str(HERE/'verify-turn.py'))['validate'](report)
    need(report['protect']['p1']==PROTECT and report['lost']['p1']==COMBINED, 'migration roots')
    dest.mkdir(mode=0o700, parents=True)
    rows = {}
    with tempfile.TemporaryDirectory(prefix='turn-', dir='/dev/shm') as tmp:
        work = Path(tmp)
        archive = prepare(root, lab/'update-tests/qemu/usr/gen_init_cpio', work)
        disk = work/'usb.raw'
        for case, source, image in [('invalid','start',BASE), ('held','start',BASE),
                                    ('protect','start',PROTECT), ('combined','start',COMBINED),
                                    ('final','lost',BASE)]:
            row = report[source]
            p2 = pin(src/source/'p2.ext4', row['p2'])
            need(p2.stat().st_size == 24*M, 'p2')
            if case != 'held':
                disk.unlink(missing_ok=True)
                # Same partition geometry as the writer. Keep ext4 at its original 24 MiB.
                state = work/'padded'
                shutil.copyfile(p2, state)
                with state.open('ab') as stream:
                    stream.truncate(256*M)
                harness['DISK']['make_disk'](files[image], state, disk)
                before = outside(disk)
                baseline = journal(p2, row)
            entry = boot(qemu, kernel, dtb, harness['usb_hotplug'], archive(case),
                         disk, case, dest/(case+'.log'))
            need(outside(disk) == before, 'GPT or p1 or padding changed')
            post = dest/(case+'.ext4')
            with disk.open('rb') as f:
                f.seek(129*M)
                post.write_bytes(f.read(24*M))
            need(journal(post, row) == baseline, 'changed application records')
            changed = case in ('invalid','held')
            need((sha(post) != row['p2']) == changed, 'p2 write boundary')
            entry.update(p1=image, fixture=source, journal=baseline, before_p2=rows['invalid']['after_p2']
                         if case=='held' else row['p2'], after_p2=sha(post), outside=before)
            rows[case] = entry
            print('PASS', case, entry['records'], flush=True)
        need(len({r['boot'] for r in rows.values()}) == len(rows), 'duplicate boot')
    output = dict(offline=True, rootfs_input=ROOT, kernel=KERNEL, fixture=TEST,
                  migration=sha(src/'report.json'), tests=rows, p1_written=False,
                  scope='ARM926 lab PID1, no switch, no data disks, invalid bundle real stage, successful tool statuses simulated')
    (dest/'receipt.json').write_text(json.dumps(output,indent=2)+'\n')


if __name__ == '__main__':
    main()
