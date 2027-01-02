# SPDX-License-Identifier: GPL-3.0-or-later
"""Validate actual delivery, selected member, retry and data before and after repair."""
import json
from pathlib import Path
import re
import sys

from diagv3.virtio.reduce import ZERO, expected
from read04.mdcheck.replay import digest, require
from .guest import P1


def check(text, side):
    text = text.replace('\r', '')
    require(not re.search(r'BUG:|WARNING: CPU:|Kernel panic|Oops:|Call [Tt]race:|FAILED|Unhandled fault',text), 'guest warning')
    lba, page, member = expected(0)  # same offset for both
    drive, peer = ('sdb', 'sdc')[side], ('sdc', 'sdb')[side]
    read = f'I/O error, dev {drive}, sector {lba+2048} op 0x0:(READ)'
    write = 'I/O error, dev sdd, sector 34816 op 0x1:(WRITE)'
    got = page + '  /tmp/got'
    # printk and its dmesg copy describe one error. Keep initial choices only.
    errors = re.findall(r'^I/O error, dev .*?\([A-Z]+\)', text, re.M)
    require(errors == [read,read] + ([] if side else [write,write]), 'delivered errors')
    initial = text.split('READ-DONE')[0]
    picks = re.findall(r'^R4 pick lba=32768 .*$', initial, re.M)
    size = 1024 if side else 8
    require(picks == [f'R4 pick lba=32768 len={size} slot={side} retry=0 ff={1-side}',
                      f'R4 pick lba=32768 len={size} slot=0 retry=1 ff=1'], 'retry')
    branch = ['R4 pick lba=31744 len=1024 slot=0 retry=0',
              'R4 entry pending=1 seq=31744 next=32768 recovery=0 degraded=0 rotmix=0',
              'R4 check lba=32768 source=0 pending=1'] if side else []
    evidence = ['NEGATIVE-SHA','NEGATIVE-ABI','IDENTITY LDMIA-U',
                f'CASE rw {side} {1-side}', f'RETRY-BEGIN {drive} {lba}', read,
                f'{drive}3: rescheduling sector {lba}', got, *branch, *picks,
                'READ-DONE', read, f'redirecting sector {lba} to other mirror: sdb3',
                'REDIRECT-OK', f'mdadm: hot removed /dev/{drive}3',
                got, 'DEGRADED-OK','mdadm: added /dev/sdd3', got,'RECOVER-READ']
    bbl = []
    if not side:
        bbl = [list(map(int,p.split())) for p in text.split('\nbad_blocks\n')[1].split('unacknowledged_bad_blocks')[0].splitlines()]
        require(any(a<=lba and a+n>=lba+8 for a,n in bbl), 'BBL covers sentinel')
        evidence += [write, write, '[2/2] [UU]', 'SPARE-STATE 0 idle in_sync,write_error,want_replacement',
                     'bad_blocks\n', 'unacknowledged_bad_blocks\n', page+'  /tmp/peer',ZERO+'  /tmp/spare',
                     got,'BAD-RANGE-OK','mdadm: hot removed /dev/sdd3',got,'mdadm: added /dev/sde3',
                     got,'REPLACEMENT\n','REPLACEMENT-OK in_sync']
    evidence += [got,got,'SYNC 0 0\n']
    for disk in (peer, 'sdd' if side else 'sde'):
        evidence += [f'1023+0 records in\n1023+0 records out\nMEMBER {disk} {member}  -\n']
    evidence += ['RR-RETURN','payload: OK','payload: OK','mdadm: stopped /dev/md0',
                 'mdadm: /dev/md0 has been started with 2 drives.', 'payload: OK',
                 'Pass 5: Checking group summary information', 'mdadm: stopped /dev/md0',
                 f'VERIFIED LDMIA-U fault{side} raid1 2 1.0','FINISH rc=0','System halted instead']
    for item in evidence:
        require(item in text, item)
        text = text.split(item,1)[1]
    return dict(delivered=[read]+([] if side else [write]), bbl_sectors=bbl,
                selection=branch+picks, sentinel_sha256=page, member_sha256=member)


def controls(raw, side):
    # Check essential witnesses independently from the digest of the transcript.
    seeds = ['I/O error, dev', 'retry=1', 'MEMBER sd', 'RECOVER-READ']
    seeds += ['R4 check lba=32768', 'retry=0 ff=0'] if side else ['32768 128','BAD-RANGE-OK']
    for seed in seeds:
        require(seed in raw, seed)
        try:
            check(raw.replace(seed,'missing',1),side)
        except ValueError:
            continue
        raise ValueError('accepted missing evidence '+seed)


def report(base):
    build = json.loads((base/'build.json').read_text())
    out = {'build':build,'p1':P1, 'profile':'relative512', 'hdd_next_kib':512}
    for side, name in enumerate(('fault','triple')):
        folder = base/name/'run'
        trial = folder/f'fault{side}'
        start = json.loads((trial/'start.json').read_text())
        opts = json.loads((folder/'options.json').read_text())
        require(opts['nic']=='none' and opts['controller']=='virtio-scsi-pci,id=fixture', 'scope')
        require(start['boot']['root_md']==P1 and start['boot']['kernel']==build['zImage']==opts['kernel'], 'kernel')
        require(start['kit']['raid1.ko']==build['raid1.ko'] and start['kit']['note']==build['note'], 'module')
        for f, pin in json.loads((trial/'end.json').read_text()).items():
            require(digest(trial/f)==pin, f)
        raw = (trial/'console').read_bytes().decode()
        out[name] = check(raw,side)
        controls(raw,side)
        out[name]['inputs'] = {str(f.relative_to(base)):digest(f) for f in
                               (folder/'options.json',trial/'start.json',trial/'end.json',trial/'console')}
        if not side:
            out[name]['inputs'][str((folder/'trace').relative_to(base))] = digest(folder/'trace')
    return out


if __name__ == '__main__':
    print(json.dumps(report(Path(sys.argv[1])),indent=2,sort_keys=True))
