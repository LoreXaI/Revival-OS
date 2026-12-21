# SPDX-License-Identifier: GPL-3.0-or-later
"""Count process creations of selected shell fragments on synthetic files only.

Run on Linux from qk01. Pass a trusted ash argv after the module name.
strace follows only the fixture launched here. No attachment to system services.
"""
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

FD = r"""
inode=1234
found=no
for fd in entries/*; do
    if test "$(readlink "$fd" 2>/dev/null || :)" = "socket:[$inode]"; then found=yes; break; fi
done
test "$found" = yes
"""
READ = r"""
verify() {
    value=
    extra=
    {
        IFS= read -r value || return 1
        test "$value" = "$2" || return 1
        if IFS= read -r extra || test -n "$extra"; then return 1; fi
    } < "$1" || return 1
    return 0
}
"""
IRQ = r"""
(
    irq=$(awk -v v=30: '$1==v && $NF=="eth0" {print $2; n++} END{exit n!=1}' interrupts)
    test "$irq" = 50
)
"""


def count(argv, command, root):
    with tempfile.TemporaryDirectory(dir=root) as trace:
        out = Path(trace)/'child'
        subprocess.run(['strace', '-ff', '-qq', '-o', str(out), '-e',
                        'trace=clone,clone3,fork,vfork', *argv, '-c', 'set -eu\n'+command],
                       cwd=root, env={'PATH':'/usr/bin:/bin', 'LC_ALL':'C'},
                       check=True, capture_output=True, timeout=15)
        result = 0
        for path in out.parent.glob('child.*'):
            for line in path.read_text().splitlines():
                if not re.match(r'^(clone3?|v?fork)\(', line) or 'CLONE_THREAD' in line:
                    continue
                if re.search(r' = [1-9][0-9]*$', line):
                    result += 1
                elif not re.search(r' = -1 ', line):
                    raise ValueError('incomplete creation record')
        return result


def probe(argv):
    with tempfile.TemporaryDirectory() as name:
        root = Path(name)
        (root/'field').write_text('idle\n')
        (root/'interrupts').write_text('30: 50 eth0\n')
        entries = root/'entries'
        entries.mkdir()
        counts = {}
        for n in (1,4,16,32):
            for i in range(n):
                (entries/f'{i:03d}').symlink_to('socket:[1234]' if i == n-1 else 'pipe:[8]')
            counts[str(n)] = count(argv, FD, root)
            for path in entries.iterdir():
                path.unlink()
        observed = dict(empty=count(argv,'true',root), fd_search=counts,
                        eleven_cat=count(argv, 'test "$(cat field)" = idle\n'*11,root),
                        eleven_builtin=count(argv, READ+'verify field idle\n'*11, root),
                        irq_fragment=count(argv, IRQ,root))
    if observed['empty'] or not observed['eleven_cat']:
        raise ValueError('unsupported shell or trace')
    return dict(schema='eth06-fork-fixture-v1', counts=observed, fit_allowed=False,
                source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                physical=False, cpu_cost=None, historical_task_attribution=None)


if __name__ == '__main__':
    print(json.dumps(probe(sys.argv[1:] or ['/usr/bin/busybox','ash']),indent=2,sort_keys=True))
