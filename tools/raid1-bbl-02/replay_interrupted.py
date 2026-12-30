"""Reduce six ARM926 boots into anonymous evidence.

Usage: replay_interrupted.py seed extra before services loopback media
The first two directories are the exact seed and fixture overlay. The rest
are the outputs of interrupted.py before, interrupted.py services,
services.py (without active), and interrupted.py media respectively.
The command reads private files offline and prints only digests and labels.
"""
from pathlib import Path
import hashlib
import json
import sys


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def check(condition, label):
    if not condition:
        raise ValueError(label)


def guest(root, desired, scenario, expected_boot):
    before = json.loads((root / 'start.json').read_bytes())
    proof = json.loads((root / 'end.json').read_bytes())
    check(proof == {f: sha(root / f) for f in ('console', 'start.json')}, 'closure')
    kit = before['kit']
    check(sha(root / 'guest.sh') == kit['guest.sh'], 'script')
    check({n: kit[n] for n in desired} == desired, 'input')
    check(kit['scenario'] == hashlib.sha256((scenario + '\n').encode()).hexdigest(), 'case')
    check(('write' in kit) == (scenario == 'services'), 'mode')
    check(before['boot'] == expected_boot, 'different boot kit')
    text = (root / 'console').read_bytes().decode().replace('\r', '').splitlines()
    check([s for s in text if s.startswith('FINISH ')] == ['FINISH rc=0'] and
          text.count('VERIFIED LDMIA-U bbl raid1 2 1.0') == 1 and
          not any('Oops:' in s for s in text), 'boot')
    return proof, text


def run(seed, extra, before, services, loopback, media):
    desired = {n: sha(extra / n) for n in ('managed', 'layout', 'storage-bbl-meta')}
    baseline = json.loads((before / '0' / 'start.json').read_bytes())['boot']
    rows = {}
    for case, out, cmd, verdict in (('before', before, 'mount', 'legacy'),
                                    ('services', services, 'recover', 'ready')):
        first, lines = guest(out / '0', desired, case, baseline)
        check(lines.count('INTERRUPTED ' + case) == 1, 'first')
        second, lines = guest(out / '1', desired, case, baseline)
        refused = [s for s in lines if s.startswith('REFUSED ')]
        check(refused == ['REFUSED silent ' + cmd, 'REFUSED export bbl-mount',
                          'REFUSED export bbl-recover', 'REFUSED export ' + cmd,
                          'REFUSED final-health'], 'faults')
        # One payload check in the kit, then one on the recovered filesystem.
        check(lines.count('RECOVERED ' + case + ' ' + verdict) == 1 and
              lines.count('payload: OK') == 2, 'recovery')
        rows[case] = dict(first=first, second=second, rejected=refused, verdict=verdict)
        if case == 'before':
            for n in ('member0', 'member1'):
                check(sha(seed / n) == sha(out / '0' / n) == sha(out / '1' / n), 'unchanged')
            rows[case]['members_equal_to_seed_at_both_stops'] = 2
    proof, lines = guest(loopback, desired, 'services', baseline)
    deliveries = [s for s in lines if s.startswith('DELIVERY ')]
    check(deliveries == ['DELIVERY ' + srv + ' ' + t for t in ('before', 'after')
                         for srv in ('SMB311', 'NFS3')], 'loopback')
    rows['loopback'] = dict(proof=proof, deliveries=deliveries)
    proof, lines = guest(media, desired, 'before', baseline)
    fault = [s for s in lines if s.startswith('MEDIA-REFUSED ')]
    modes = ('invalid', 'failed-output', 'empty', 'malformed', 'same', 'moved')
    check(fault == ['MEDIA-REFUSED ' + kind + ' ' + mode for mode in modes
                    for kind in ('strict', 'ordinary') if (kind, mode) != ('ordinary', 'moved')]
          and lines.count('MEDIA-MOVED-ORDINARY') == 1, 'media')
    rows['media'] = dict(proof=proof, rejected=fault, ordinary_other_configured_root=True)
    return dict(overlay=desired, arm926=rows)


if __name__ == '__main__':
    if len(sys.argv) != 7:
        raise SystemExit(__doc__)
    print(json.dumps(run(*map(Path, sys.argv[1:])), sort_keys=True, indent=2))
