"""Reduce sealed RX2R ARM926 loopback runs. Do not copy raw output to the wiki."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

BASE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(BASE / 'guest'), str(BASE / 'rx2')]
import pressure
from faults import evidence
from reduce import delta, group, reduce_run, require

KERNEL = 'eb6a23fa971034ca4df2b87846c2b0e43858953780014cff19d1620ee3e4b6f5'
CONTROL = '31980df9ba4d0b7fae0fd9d5f683b934b80aa695fa3f0099706cb8f37e78be83'
NFSD = '7f1d43b7851540af1f35eb37e6f56a1efd2abe5e1bc05c4a17006e73667fbdd5'
SUNRPC = 'e560f73ade97d6ce4e4b936fbc4e6ffef226aafd0abe1272ac68e5de94b0029c'
RAID1 = '6ec4adcdeb62b21182223669dc932e86866b778ee35932636e97f1283a3676b6'
BASE_MODULES = {
    'grace.ko': 'b554d028927aecb34b12d42619e0f4dd586c174aa3375a7b05cbb547a7b05f59',
    'lockd.ko': '61798c335f5b6f1c449d85febad3f7e6e6b1570be8a9dc7833f93e92ef9bc990',
    'nfs.ko': '7fa15b5f76374b3ace8f747e032c6990d84101bc0c36c88760ae066900ffb4aa',
    'nfsv3.ko': '9a19648e92950931a341620e73de87fb2a9d41135570f43305ea9db1ddcee9ae',
}
ORDERS = dict(pair='0 20 23 23 20 0', mixed='23', short='20 23', errors='23',
              drain='23 0', live='23', ab='0 23', ba='23 0', refill2='20 23', retry='23')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sealed(folder, name, order):
    run = folder / 'run'
    seal = json.loads((run / 'end.json').read_bytes())
    require(seal == {k: digest(run / k) for k in ('console', 'start.json')}, 'seal')
    meta = json.loads((run / 'start.json').read_bytes())
    kit = meta['kit']
    require(meta['boot']['kernel'] == KERNEL == digest(folder / 'd16/native')
            and kit['control'] == CONTROL and kit['raid1.ko'] == RAID1
            and meta['case'] == ['raid1', 2, '1.0'] and meta['tag'] == 'LDMIA-U'
            and meta['mode'] == 'services', 'guest identity')
    require(all(kit[key] == pin for key, pin in BASE_MODULES.items()), 'base modules')
    require(kit['services.sh'] == digest(folder / 'services.sh'), 'service fixture')
    for key in ('nfsd.ko', 'sunrpc.ko', *BASE_MODULES):
        require(kit[key] == digest(folder / 'd16' / key), key)
    require((kit['sunrpc.ko'] != SUNRPC) == (name in ('refill2', 'retry'))
            and (kit['nfsd.ko'] != NFSD) == (name == 'retry'), 'fault module scope')
    text = (run / 'console').read_text(errors='replace')
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    require(not any(x in text for x in ('Out of memory:', 'PROBE-FAIL', 'REJECT ')), name)
    for check in ('NEGATIVE-SHA', 'NEGATIVE-ABI', 'MODULES-READY', 'BASE 32768',
                  'VETO-BUSY', 'Pass 5: Checking group summary information',
                  'control: OK', 'nfsd.ko: OK', 'sunrpc.ko: OK', 'probe: OK'):
        require(lines.count(check) == 1, check)
    require(group(lines, 'RETURN') == ['32768', '32768'], 'NFS restore')
    mounts = [s for s in lines if ' /tmp/nfs-read nfs ' in s]
    require(len(mounts) == (3 if name == 'errors' else len(order))
            and all('vers=3,' in s and 'wsize=262144,' in s
                    and 'proto=tcp,' in s for s in mounts), 'N256')
    return seal, lines


def check_faults(data, name, lines):
    events = data['test_events']
    if name == 'refill2':
        require(events == ['holes=64', 'prefix=9', 'no-progress',
                           'recovered=67/67 phase=2'], 'slot refill')
        return
    require(events[:2] == ['cut=4224 pad=3968', 'close-after-adoption']
            and set(events[2:]) == {'retry-same-xid', 'cached-WRITE'}, 'retry')
    (write,) = group(lines, 'WRITE:')
    ops, sent, timeouts = map(int, write.split()[:3])
    require(ops == 130 and sent > ops and timeouts == 0, 'transport retries')
    data.update(operations=ops, transmissions=sent, major_timeouts=timeouts)


def replay(root, name):
    order = ORDERS[name].split()
    seal, lines = sealed(root / name, name, order)
    if name in ('ab', 'ba'):
        # Keep the original RX2 pressure parser and all six omission tests.
        pins = pressure.KERNEL, pressure.CONTROL
        try:
            pressure.KERNEL, pressure.CONTROL = KERNEL, CONTROL
            data = pressure.run(root, name)
        finally:
            pressure.KERNEL, pressure.CONTROL = pins
        require(data['seal'] == seal, 'pressure seal')
        return data
    if name in ('retry', 'refill2'):
        data = evidence(root, name, order)
        check_faults(data, name, lines)
    else:
        require(not group(lines, 'RXTEST'), 'unexpected injector')
        data = reduce_run(root, name, order)
    require(data['console_sha256'] == seal['console']
            and data['start_sha256'] == seal['start.json'], 'transcript changed')
    if name == 'errors':
        _, full, odd, duo = data['counters']
        require(full[3] > 0 and full[4] == 0 and delta(odd, full)[3:] == [0, 0]
                and delta(duo, odd) == [512, 512, 0, 0, 0], 'ENOSPC recovery')
    if name == 'live':
        _, files, unlinked = data['counters']
        require(files == [1024, 1024, 0, 0, 0]
                and delta(unlinked, files) == [1536, 1536, 0, 0, 0], 'live inode')
    return data


def main():
    global KERNEL
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('--case', choices=ORDERS, action='append',
                        help='partial review of a sealed case, repeatable')
    parser.add_argument('--unified', action='store_true')
    args = parser.parse_args()
    if args.unified:
        KERNEL = 'd2a61275bc016df67ca51d699e5b4fc31f1dbc2b2b69f77c2a484829698d25bb'
    names = args.case or ORDERS
    results = {name: replay(args.root, name) for name in names}
    report = dict(guest='RX2R ARM926 loopback NFSv3 TCP N256 tmpfs', kernel=KERNEL,
                  control=CONTROL, nfsd=NFSD, sunrpc=SUNRPC, raid1=RAID1,
                  complete=(set(results) == set(ORDERS)),
                  stats=['offered', 'adopted', 'cache', 'errors', 'noslot'],
                  available=['before', 'after_reserve', 'min_end_round', 'after_release'],
                  mem=['before_arm', 'after_work', 'after_disarm'], runs=results)
    if args.unified:
        report['guest'] = report['guest'].replace('RX2R', 'RXRA512')
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
