"""Reproduce the g13 residual-integrity result from private guest artifacts."""
from pathlib import Path
import copy
import json
import re
import sys
import tempfile

from generate import HERE, derive
from reduce import KERNEL, ZERO, expected, require, sha

LABELS = [('baseline', 'recovering', 'latent', 'reassembled'),
          ('reboot-ro', 'reboot-rw', 'second-recovery', 'restored'),
          ('reboot-ro', 'reboot-rw', 'verified')]
RECOVERING = {'recovering', 'second-recovery'}
FAULTED = {'1.latent', '1.reassembled', '2.reboot-ro', '2.reboot-rw'}
PROBES = [
    [(4096,0,0,0,0),(4096,1,-1,0,0),(4096,0,-1,1,0),(4096,0,-1,1,1),(4096,0,-1,0,0)],
    [(0,0,-1,0,1),(4096,0,-1,0,0),(4096,0,-1,1,0),(4096,0,-1,1,1),(4096,0,0,0,0),(0,0,-1,0,0)],
    [(0,0,-1,0,1),(4096,0,0,0,0),(0,0,-1,0,0)]]
SHA = r'[0-9a-f]{64}'


def ranges(raw):
    spans = []
    for line in raw.splitlines():
        start, length = map(int, line.split())
        require(start >= 0 and length > 0, 'bad interval')
        end = start + length
        if spans:
            require(start >= spans[-1][1], 'overlap')
            if start == spans[-1][1]:
                spans[-1][1] = end
                continue
        spans.append([start,end])
    return spans


def sample(key, raw):
    name = key.split('.')[1]
    recovering = name in RECOVERING
    wanted = 'sdb' if name == 'baseline' else (
        'sdd' if name == 'recovering' or key in FAULTED else 'sde')
    md = dict(re.findall(r'^MD (\w+) (.+)$',raw,re.M))
    require(md['metadata_version'] == '1.0' and md['degraded'] == str(int(recovering))
            and md['mismatch_cnt'] == '0', 'md health')
    require(md['sync_action'] == ('recover' if recovering else 'idle'), 'sync_action')
    require(md['array_state'] == ('readonly' if name in ('reassembled','reboot-ro') else 'clean'),
            'array_state')
    if name in ('restored','verified'):
        require(md['last_sync_action'] == 'check', 'missing check')
    status = '[_U]' if recovering else '[UU]'
    require(status in raw, 'mdstat')
    devices = {}
    for d, section in re.findall(r'^DEVICE (sd[b-e])\n(.*?)^DEVICE-END$', raw, re.M | re.S):
        flags = 'spare' if recovering and d == wanted else 'in_sync'
        if key == '1.latent' and d == 'sdd':
            flags += ',write_error,want_replacement'
        attrs = {attr:val.strip() for attr,val in
                 re.findall(r'^ATTR (\w+)\n(.*?)(?=^ATTR |\Z)', section,re.M|re.S)}
        require(attrs['state'] == flags and attrs['errors'] == attrs['offset'] == '0', 'device')
        require(attrs['slot'] == str(int(d=='sdc')), 'slot')
        bb = ranges(attrs['bad_blocks'])
        require(bb == ([[32768,34688]] if key in FAULTED and d=='sdd' else []), 'bad_blocks')
        require(not attrs['unacknowledged_bad_blocks'], 'unacknowledged')
        attrs['bad_blocks'] = [list(map(int, x.split())) for x in attrs['bad_blocks'].splitlines()]
        attrs['unacknowledged_bad_blocks'] = []
        devices[d] = attrs
    require(set(devices) == {'sdc',wanted}, 'member pair')
    return dict(md=md, status=status, devices=devices)


def metadata(raw, stale):
    pairs = re.findall(r'^/dev/(sd[c-e])3:\n(.*?)(?=^/dev/|\Z)',raw,re.M|re.S)
    require([d for d,_ in pairs] == ['sdc','sdd' if stale else 'sde'], 'metadata pair')
    result = {}
    for disk, section in pairs:
        m = dict(re.findall(r'^ +([A-Za-z ]+?) +: (.+)$',section,re.M))
        fault = disk == 'sdd'
        require(m['Version'] == '1.0' and m['Raid Level'] == 'raid1' and
                m['State'] == 'clean' and m['Checksum'].endswith(' - correct') and
                m['Array State'].startswith('AA ') and
                m['Device Role'] == 'Active device '+str(int(disk=='sdc')), 'metadata')
        require(m['Feature Map'] == ('0x8' if fault else '0x0') and
                ('bad blocks present' in m['Bad Block Log']) == fault, 'bad block log')
        result[disk] = dict(feature=m['Feature Map'], events=int(m['Events']),
                            bad_blocks_present=fault, checksum_correct=True)
    require(len(set(re.findall(r'Array UUID : (.+)',raw))) == 1, 'array identity')
    return result


def continuity(media):
    for i in [0,1]:
        a = media[i]['after']
        require(a == media[i+1]['before'] and set(a) == {'member'+str(n) for n in range(4)}
                and all(re.fullmatch(SHA,h) for h in a.values()), 'media change')


def analyze(logs):
    _, block, member = expected(0)
    states = {}
    for i, log in enumerate(logs):
        require(not re.search(r'BUG:|WARNING: CPU:|Kernel panic|Oops:|Call [Tt]race:|FAILED',log),
                'kernel failure')
        require(log.count('FINISH rc=0') == 1 and 'System halted instead' in log, 'shutdown')
        require(re.findall(r'^ROT (.*)$',log,re.M) == ['sd'+d+' 1' for d in 'bcde'], 'rotation')
        require(re.findall(r'^(.+)  /tmp/got$',log,re.M) == [block]*[5,6,3][i], 'content')
        probes = re.findall(r'^RRPROBE .+$',log,re.M)
        require(probes == [f'RRPROBE lba=32768 kb={k} retry={t} rr={r} degraded={d} recovery={s}'
                           for k,t,r,d,s in PROBES[i]], 'RR decision')
        captures = re.findall(r'^STATE (\S+)\n(.*?)^STATE-END \1$',log,re.M|re.S)
        require(tuple(n for n,_ in captures) == LABELS[i], 'state sequence')
        for name, raw in captures:
            key = f'{i+1}.{name}'
            states[key] = sample(key, raw)
    first, second, last = logs
    errors = re.findall(r'^I/O error, dev .*?\([A-Z]+\)', ''.join(logs), re.M)
    require(errors == ['I/O error, dev sdb, sector 34816 op 0x0:(READ)']*2 +
            ['I/O error, dev sdd, sector 34816 op 0x1:(WRITE)']*2, 'fault delivery')
    require(block+'  /tmp/peer' in first and ZERO+'  /tmp/spare' in first and 'BAD-RANGE-OK' in first,
            'component contrast')
    require('RESTART 1' in first and 'RESTART 2' in second and
            'mdadm: hot removed /dev/sdd3' in second and 'mdadm: added /dev/sde3' in second,
            'replacement')
    for log in (second,last):
        require('SYNC 0 0' in log, 'check')
    meta = re.findall(r'^META (\S+)\n(.*?)^META-END \1$', ''.join(logs),re.M|re.S)
    require([n for n,_ in meta] == ['latent','restart','restored','restart'] and
            meta[0][1] == meta[1][1] and meta[2][1] == meta[3][1], 'examine continuity')
    require(len(set(re.findall(r'Array UUID : (.+)', ''.join(logs)))) == 1, 'same array')
    for letter in ('sdc','sde'):
        require(f'1023+0 records out\nMEMBER {letter} {member}  -' in last, 'member content')
    require(last.split('STATE-END verified')[-1].count('payload: OK') == 3 and
            'Pass 5: Checking group summary information' in last and
            'VERIFIED LDMIA-U fault0 raid1 2 1.0' in last, 'final filesystem')
    return dict(states=states, metadata_before_restarts=[metadata(meta[0][1],True),
                metadata(meta[2][1],False)], data_sha256=member, block_sha256=block,
                spare_block_sha256=ZERO)


def negatives(logs, media):
    tests = {
        'rotational':(0,'ROT sdd 1','ROT sdd 0'),
        'EIO':(0,'(WRITE)','(READ)'),
        'stale':(0,ZERO,expected(0)[1]),
        'gap':(1,'33280 512','33281 511'),
        'overlap':(1,'33280 512','33279 513'),
        'unacked':(1,'ATTR unacknowledged_bad_blocks\n','ATTR unacknowledged_bad_blocks\n2 1\n'),
        'feature':(1,'Feature Map : 0x8','Feature Map : 0x0'),
        'flags':(0,'ATTR state\nin_sync,write_error,want_replacement','ATTR state\nin_sync'),
        'RR_bad':(1,'kb=4096 retry=0 rr=-1','kb=4096 retry=0 rr=0'),
        'RR_clean':(2,'kb=4096 retry=0 rr=0','kb=4096 retry=0 rr=-1'),
        'mismatch':(2,'MD mismatch_cnt 0','MD mismatch_cnt 1'),
        'member':(2,expected(0)[2],ZERO),
        'reboot':(2,'FINISH rc=0','FINISH rc=1'),
    }
    for key, (i, old, new) in tests.items():
        bad = logs.copy()
        require(old in bad[i],key)
        bad[i] = bad[i].replace(old,new,1)
        try:
            analyze(bad)
        except ValueError:
            continue
        raise ValueError('accepted '+key)
    bad = copy.deepcopy(media)
    bad[1]['before']['member2'] = ZERO
    try:
        continuity(bad)
    except ValueError:
        return list(tests)+['changed_disk']
    raise ValueError('accepted disk swap')


def report(root):
    paths = ['console1','console2','fault0/console']
    logs = [(root/n).read_bytes().decode().replace('\r','') for n in paths]
    media = [json.loads((root/f'media{i}.json').read_text()) for i in (1,2,3)]
    continuity(media)
    for i in [0,1]:
        require(media[i]['console'] == sha(root/paths[i]),'console manifest')
    end = json.loads((root/'fault0/end.json').read_text())
    require(end == {f:sha(root/'fault0'/f) for f in ['start.json','console']}, 'final manifest')
    start = json.loads((root/'fault0/start.json').read_text())
    require(start['boot']['kernel'] == KERNEL['trace'] and start['case'] == ['raid1',2,'1.0'], 'build')
    require((root/'options.json').read_bytes() == (root.parents[1]/'g11/options.json').read_bytes(),
            'g11 configuration')
    require(sha(root/'options.json') == 'a91dca22263faf0a23d8186b2db722811b22c9bbf40c082fdbd5d53b71753b3c', 'sealed options')
    require('PASS 0 '+sha(root/'fault0/end.json') in (root/'host.log').read_text(), 'host')
    require(start['kit']['fault.sh'] == sha(root/'recipe/retry.sh') and
            start['kit']['reboot.sh'] == sha(root/'recipe/reboot.sh') and
            start['kit']['guest.sh'] == 'd5fb6310ac3ddfefd8213efea5c7f6cc1fbac274d3453e1b29981b8d4e0a19f6',
            'loaded recipe')
    require('Write (sector 34816, count 1920)' in (root/'trace1').read_text(), 'trace')
    with tempfile.TemporaryDirectory() as work:
        dest=Path(work)/'fixture'
        derive(dest)
        for f in dest.iterdir():
            require(sha(f) == sha(root/'recipe'/f.name),f.name)
    pins = {f.relative_to(root).as_posix():sha(f) for f in sorted(root.rglob('*')) if f.is_file()}
    return dict(schema='diag-v3/residual-g13-1', platform='ARM926 Virtio-SCSI guest, trace',
                scope='3 clean shutdowns, 2 fresh QEMU starts on the same four synthetic disks; no power cut',
                kernel=KERNEL['trace'], private_sha256=pins, readbacks_4KiB=[5,6,3],
                device_bad_blocks_units='start, count in 512-byte sectors',
                retained_interval_half_open=[32768,34688], member_data_sectors=130944,
                media_continuity=True, examine_equal_on_restart=True,
                probe_columns=['kb','retry','rr','degraded','recovery_nonzero'], probes=PROBES,
                negatives=negatives(logs,media), **analyze(logs))


if __name__ == '__main__':
    text=json.dumps(report(Path(sys.argv[1])),indent=2,sort_keys=True)+'\n'
    if len(sys.argv)==3:
        require(text == Path(sys.argv[2]).read_text(), 'receipt')
        print('PASS g13 3 boots 11 snapshots 14 negative controls')
    else:
        sys.stdout.write(text)
