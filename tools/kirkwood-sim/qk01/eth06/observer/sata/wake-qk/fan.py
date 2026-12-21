"""Feed QK thermal decisions through the unmodified r5 shell fan policy."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


REPLAY = r"""
. "$1"
while read -r now left right; do
    if [ "$now" = reset ]; then
        fan_level=medium fan_pending= fan_since=0
        continue
    fi
    if [ "$left" = fallback ]; then left= right=; fi
    target=$(fan_target "$fan_level" 36000 "$left" "$right" normal)
    fan_update_level "$target" "$now"
    printf '%s %s %s %s\n' "$now" "$target" "$fan_level" "${fan_pending:--}"
done
"""


def main(guest, policy, emulator, root):
    busybox = root / 'bin/busybox'
    assert digest(policy) == '3e75acc6b58724b29834ce15bb401e667b0dd5b1670aea484c53c48852304098'
    assert digest(busybox) == '2140553f24b1b34d1e29cba688e003dab85dca619bee1d67102a1e748979a897'
    lines, keys = [], []
    for arm in ('stock', 'final'):
        cases = json.loads((guest / (arm + '.json')).read_bytes())['scenarios']
        for case, frames in sorted(cases.items()):
            lines.append('reset')
            for stamp in sorted(frames, key=int):
                fields = frames[stamp]['fan']
                assert len(fields) == 2 or fields == ['fallback']
                lines.append(' '.join([stamp, *fields]))
                keys.append((arm, case, stamp))
    lines.extend(['reset', '1 fallback', '2 31 31', '61 31 31', '62 31 31', '63 fallback'])
    proc = subprocess.run([str(emulator), '-cpu', 'arm926', '-L', str(root),
                           str(busybox), 'sh', '-ec', REPLAY, 'replay', str(policy.resolve())],
                          text=True, input='\n'.join(lines)+'\n', capture_output=True,
                          timeout=20, check=True)
    rows = proc.stdout.splitlines()
    assert not proc.stderr and len(rows) == len(keys)+5 == 117
    assert rows[-5:] == ['1 full full -', '2 high full high', '61 high full high',
                         '62 high high -', '63 full full -']
    out = {'stock': {}, 'final': {}}
    for (arm, case, stamp), line in zip(keys, rows[:-5]):
        now, target, level, pending = line.split()
        assert stamp == now
        if case in ('direct', 'direct0'):
            assert level == 'medium'
        elif stamp == '3368':
            assert (target, level, pending) == ('full', 'full', '-')
        elif int(stamp) > 3368:
            assert level == 'full'
        out[arm].setdefault(case, {})[stamp] = [target, level, pending]
    assert out['stock']['early']['3401'] == ['full', 'full', '-']
    assert out['final']['early']['3401'] == ['high', 'full', 'high']
    print(json.dumps(dict(samples=out, independent_hysteresis=rows[-5:],
                          columns=['target', 'level', 'pending'], policy=digest(policy),
                          busybox=digest(busybox), soc_mC=36000, pic='normal',
                          initial='medium', fit_allowed=False), indent=2, sort_keys=True))


if __name__ == '__main__':
    main(*map(Path, sys.argv[1:]))
