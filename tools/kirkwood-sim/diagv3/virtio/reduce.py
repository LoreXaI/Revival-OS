"""Offline verifier for the disposable Virtio-SCSI guest. No devices opened."""
import hashlib
import json
from functools import lru_cache
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
CASES = {  # profile, faulty side, first spare write EIO, direct MD read before removal
    'g05': ('trace', 0, False, False), 'g06': ('trace', 1, False, False),
    'g08': ('plain', 1, False, False), 'g09': ('plain', 0, False, False),
    'g10': ('trace', 0, True, False), 'g11': ('trace', 0, True, True),
}
CONFIG = 'b175c4f0e830bfe350fb0fac3115cc7fc7cb715912529d20807cd982645c24e7'
RA = '8b0358db18d6f50b49508ae51900ece0209ec4834842ac15f45cc01185883665'
RUNNER = '6a76c359d0218293a89ac3c816d4a86f23781278d0f2f0c479bc3323f025280f'
KERNEL = {
    'trace': '0617104b59e22ef2e085a6d7f631ed4fceb9ba8482be71a6f1a545481d435b52',
    'plain': '03e78606c82ef0664ca3a6cfbf29c0ad7e21e1be2439061bb07d8a556b95e1de',
}
ZERO = hashlib.sha256(bytes(4096)).hexdigest()


def require(ok, label):
    if not ok:
        raise ValueError(label)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@lru_cache(maxsize=2)
def expected(side):
    # Recreate just the required page from run.py, then hash the complete
    # zero-initialized data extent with that one page written, before mkfs.
    lba = (32768, 130816)[side]
    off = (lba * 512) % (8 << 20)
    i = off // 131072
    page = bytes((31 * j + (j >> 8) + i) & 255
                 for j in range(off % 65536, off % 65536 + 4096))
    member = hashlib.sha256()
    for b in range(130944 // 8):
        member.update(page if b == lba // 8 else bytes(4096))
    return lba, hashlib.sha256(page).hexdigest(), member.hexdigest()


def check_console(text, profile, side, write, badread):
    text = text.replace('\r', '')
    require(not re.search(r'BUG:|WARNING: CPU:|Kernel panic|Oops:|Call trace:|'
                          r'Call Trace:|FAILED|Unhandled fault', text), 'guest warning')
    lba, digest, member = expected(side)
    drive, peer = ('sdb', 'sdc')[side], ('sdc', 'sdb')[side]
    read = f'I/O error, dev {drive}, sector {lba+2048} op 0x0:(READ)'
    fault = 'I/O error, dev sdd, sector 34816 op 0x1:(WRITE)'
    got = digest + '  /tmp/got'
    # printk and its dmesg copy refer to one event.
    errors = re.findall(r'^I/O error, dev .*?\([A-Z]+\)', text, re.M)
    require(errors == [read, read] + [fault, fault] * write, 'delivered I/O errors')
    redirect = re.findall(rf'^md/raid1:md0: redirecting sector {lba} to other mirror: (sd[bc]3)$',
                          text, re.M)
    require(len(redirect) == 1, 'redirect')
    probes = [(4096, 0, side, 0, 0), (4096, 1, -1, 0, 0)]
    degraded = [(4096, 0, -1, 1, 0), (4096, 0, -1, 1, 1)]
    probes += degraded
    sequence = ['ROT sd' + d + ' 1' for d in 'bcde'] + [
        'mdadm: array /dev/md0 started.', f'CASE rw {side} {int(write)}',
        f'RETRY-BEGIN {drive} {lba}', read,
        f'{drive}3: rescheduling sector {lba}', got, 'READ-DONE', read,
        f'redirecting sector {lba} to other mirror: {redirect[0]}',
        'REDIRECT-OK', 'RW-RETRY', f'mdadm: hot removed /dev/{drive}3',
        got, 'DEGRADED-OK', 'mdadm: added /dev/sdd3', got, 'RECOVER-READ']
    if write:
        sequence += [fault, fault, 'sdd3[2] sdc3[1]', '[2/2] [UU]',
                     'SPARE-STATE 0 idle in_sync,write_error,want_replacement',
                     'bad_blocks\n' + ''.join(f'{lba + 128*j} 128\n' for j in range(15))
                     + 'unacknowledged_bad_blocks\n',
                     digest + '  /tmp/peer', ZERO + '  /tmp/spare']
        if badread:
            sequence += [got, 'BAD-RANGE-OK']
            probes.append((4096, 0, -1, 0, 0))
        sequence += ['mdadm: hot removed /dev/sdd3', got, 'mdadm: added /dev/sde3',
                     got, 'REPLACEMENT\n', 'REPLACEMENT-OK in_sync']
        probes += degraded
    probes += [(4096, 0, side, 0, 0), (0, 0, -1, 0, 0)]
    wanted = [f'RRPROBE lba={lba} kb={k} retry={t} rr={r} degraded={d} recovery={s}'
              for k, t, r, d, s in probes] if profile == 'trace' else []
    require(re.findall(r'^RRPROBE.*$', text, re.M) == wanted, 'selector')
    sequence += [got, got] + wanted + ['SYNC 0 0\n']
    for disk in (peer, 'sde' if write else 'sdd'):
        sequence += [f'1023+0 records in\n1023+0 records out\nMEMBER {disk} {member}  -\n']
    sequence += ['RR-RETURN', 'payload: OK', 'payload: OK', 'mdadm: stopped /dev/md0',
                 'mdadm: /dev/md0 has been started with 2 drives.', 'payload: OK',
                 'Pass 5: Checking group summary information', 'mdadm: stopped /dev/md0',
                 f'VERIFIED LDMIA-U fault{side} raid1 2 1.0', 'FINISH rc=0\n',
                 'System halted instead']
    pos = 0
    for marker in sequence:
        found = text.find(marker, pos)
        require(found >= 0, 'missing or misplaced ' + marker)
        pos = found + len(marker)
    require(text.count('  /tmp/got') == len(probes) - 1 and text.count('FINISH rc=') == 1,
            'readbacks or end')
    return dict(profile=profile, read_eio=drive, redirect=redirect[0], md_lba512=lba,
                write_eio='sdd' if write else None, md_read_before_spare_removal=badread,
                probes=probes if wanted else None, readbacks_4KiB=len(probes)-1,
                read_sha256=digest, member_sha256=member, members=[peer,'sde' if write else 'sdd'],
                final_degraded=0, mismatch_cnt=0, ext4_reassembled_ro=True)


def rule(io, sector, flag):
    return ('[inject-error]\nevent = "none"\nerrno = "5"\n'
            f'iotype = "{io}"\nsector = "{sector}"\nonce = "{flag}"\nimmediately = "{flag}"\n')


def check_run(root, name):
    profile, side, write, badread = CASES[name]
    folder = root / name
    d = folder / f'fault{side}'
    start = json.loads((d/'start.json').read_text())
    opts = json.loads((folder/'options.json').read_text())
    pins = {f: sha(d/f) for f in ('start.json', 'console')}
    require(json.loads((d/'end.json').read_text()) == pins, 'end manifest')
    require(f'PASS {side} {sha(d/"end.json")}' in (folder/'host.log').read_text(), 'host')
    require(start['runner'] == RUNNER and start['case'] == ['raid1', 2, '1.0']
            and start['tag'] == 'LDMIA-U' and start['mode'] == f'fault{side}', 'fixture')
    require(start['boot']['kernel'] == opts['kernel'] == KERNEL[profile], 'kernel')
    require(opts['controller'] == 'virtio-scsi-pci,id=fixture' and opts['bus_disks'] == 5
            and opts['nic'] == 'none' and 'opt01.synthetic=1' in opts['cmdline'].split()
            and opts['profile'] == 'rr-on' and opts['inject'] == 'fault', 'scope')
    require(opts['rule'] == rule('read', expected(side)[0] + 2048, 'on') and
            opts.get('spare_rule') == (rule('write', 34816, 'off') if write else None), 'rule')
    kit = start['kit']
    require(kit['fault.sh'] == sha(folder/'recipe/retry.sh') and
            kit['guest.sh'] == '033f6f5978d09b5d8de078b50eb3a858a593a45ed2a5a4072c6444181facbd1f'
            and kit['read'] == '2783653b49b6b89878626496ede9b2b064df19294d6391e4f9622abe69c731f8'
            and kit['payload'] == '13075fc05c7ca998f5bae152157908855ed28ce2ad29928af69e78b57ed02f38',
            'guest kit')
    row = check_console((d/'console').read_bytes().decode(), profile, side, write, badread)
    files = ['options.json', 'host.log', 'recipe/retry.py', 'recipe/retry.sh', 'recipe/read.c']
    if write:
        require('scsi_disk_dma_command_WRITE Write (sector 34816, count 1920)' in
                (folder/'trace').read_text(), 'write geometry')
        files.append('trace')
    row['private_sha256'] = dict(pins, end=sha(d/'end.json'), **{f:sha(folder/f) for f in files})
    return row


def negatives(root):
    """Mutate actual raw markers in memory below the outer digest gate."""
    raw = (root/'g11/fault0/console').read_bytes().decode()
    mutations = {
        'rotation': ('ROT sdc 1', 'ROT sdc 0'),
        'delivered_read': ('(READ)', '(WRITE)'),
        'delivered_write': ('(WRITE)', '(READ)'),
        'initial_selector': ('retry=0 rr=0', 'retry=0 rr=-1'),
        'retry_selector': ('retry=1 rr=-1', 'retry=1 rr=0'),
        'recovery_selector': ('rr=-1 degraded=1 recovery=1', 'rr=0 degraded=1 recovery=1'),
        'uu_selector': ('retry=0 rr=-1 degraded=0 recovery=0', 'retry=0 rr=0 degraded=0 recovery=0'),
        'bad_range': ('32768 128', '32769 128'),
        'stale': (ZERO, expected(0)[1]),
        'bad_read': ('BAD-RANGE-OK', ''),
        'replacement': ('REPLACEMENT-OK in_sync', 'REPLACEMENT-OK faulty'),
        'return': ('kb=0 retry=0 rr=-1', 'kb=0 retry=0 rr=0'),
        'mismatch': ('SYNC 0 0', 'SYNC 0 1'),
        'partial_member': ('1023+0 records out', '1022+0 records out'),
        'data': (expected(0)[2], 'f' * 64),
        'reassembly': ('has been started with 2 drives.', 'degraded'),
        'oops': ('FINISH rc=0', 'Oops:\nFINISH rc=0'),
        'closed': ('FINISH rc=0', 'FINISH rc=1'),
    }
    for key, (old, new) in mutations.items():
        require(old in raw, 'mutation ' + key)
        try:
            check_console(raw.replace(old, new, 1), *CASES['g11'])
        except ValueError:
            continue
        raise ValueError('accepted ' + key)
    return list(mutations)


def report(root):
    builds = {}
    for key, pin in KERNEL.items():
        b = json.loads((root/(key+'.json')).read_text())
        require(b['kernel'] == pin and b['config'] == CONFIG and b['ra'] == RA
                and b['observer'] == (key == 'trace'), 'build')
        builds[key] = b
    runs = {n: check_run(root, n) for n in CASES}
    for a, b in [('g05','g09'), ('g06','g08')]:
        for f in ('recipe/retry.py', 'recipe/retry.sh', 'recipe/read.c'):
            require(runs[a]['private_sha256'][f] == runs[b]['private_sha256'][f], 'matched pair')
    prior = {
        'g01': 'RO initial rr=-1 recovery=1',
        'g02': 'RO initial rr=-1 recovery=1',
        'g03': 'RW rejected by peer-only redirect expectation',
        'g07': 'WRITE EIO with [UU], rejected by degraded=1 expectation',
    }
    excluded = {}
    for n, reason in prior.items():
        path = root/n/'fault0/console'
        marker = {'g03':'FINISH rc=1','g07':'SPARE-STATE 0 idle'}.get(n, 'retry=0 rr=-1 degraded=0 recovery=1')
        require(marker in path.read_text(), 'exclusion ' + n)
        excluded[n] = dict(reason=reason, console_sha256=sha(path))
    return dict(schema='diag-v3/virtio-1', platform='ARM926 VersatilePB Virtio-SCSI, RAID1 built-in, MD 1.0',
                scope='functional only; no physical admission, no performance calibration, no RR module insertion',
                fixture_commit='11f62d77d875f4bd9d5f309120771cd2bef9480f', fixture_sha256=RUNNER,
                rotation='sysfs rotational=1 on sdb,sdc,sdd,sde before creation; no HDD mechanics',
                builds=builds, read_region_kb=[0,4096,0], md_read_ahead_kb_during_fault=0,
                data_sectors512=130944, member_hash_stage='before mkfs, after check',
                probe_columns=['kb','retry','rr','degraded','recovery_nonzero'],
                write_case=dict(spare='sdd3', spare_sector512=34816,
                                bad_blocks_md_sector512=[32768,34688], interval='[start,end)',
                                stale_4096_sha256=ZERO, spare_state='in_sync,write_error,want_replacement',
                                replacement='sde3', replacement_mode='explicit fail/remove/add'),
                runs=runs, excluded=excluded, not_run=['g04','g12'],
                rejected_mutations=negatives(root),
                source_sha256={f:sha(HERE/f) for f in
                               ['build.py','recipe.py','rotation.sh','spare.sh','reduce.py']})


if __name__ == '__main__':
    print(json.dumps(report(Path(sys.argv[1])), indent=2, sort_keys=True))
