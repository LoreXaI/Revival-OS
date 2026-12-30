#!/usr/bin/env python3
"""Materialize guest-only inputs. Never source the generated shell on the host."""
import argparse
from pathlib import Path
from shutil import copyfile
import re

HERE = Path(__file__).resolve().parent
RAM = HERE.parents[2] / 'opt02phy/ram'
ORDERS = {
    'pair': '256:0:0 256:1:0 256:2:0 256:2:1 256:2:2 256:2:2 256:2:1 256:2:0 256:1:0 256:0:0',
    'count': '64:0:0 64:2:0 64:2:2 256:0:0 256:1:0 256:2:0 256:2:1 256:2:2 512:0:0 512:2:0 512:2:2',
}


def render(name):
    template = (RAM/'services.sh').read_text()
    before = template.split('for arm in 64', 1)[0]
    after = template[template.index('\nrestore_n\n'):]
    if name in ORDERS:
        body = (HERE/'transfer.in').read_text().replace('@ORDER@', ORDERS[name]) + chr(10)
    else:
        body = (HERE/'errors.in').read_text()
        if name in ('native', 'same'):
            body = 'set +x\n\nfor b in 0 0 0; do\n' + body[body.index('    echo 262144 > "$block"'):]
            body = re.sub(r'^    echo "STATS .*\n', '', body, flags=re.M)
        if name == 'same':
            # Excluded historical reset after local truncation. Native only.
            body = body[:body.index('    (cd "$dir"; /mnt/probe ctl prefix)')] + (
                '    umount "$cl"\n    (cd "$dir"; /mnt/probe ctl prefix)\n'
                '    rm "$dir/filler"\n') + body[body.index('    for part in unaligned'):]
    return before + body + after


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('suite', choices=[*ORDERS, 'reset', 'native', 'same'])
    parser.add_argument('folder', type=Path)
    parser.add_argument('kernel', type=Path, nargs='?')
    a = parser.parse_args()
    native = a.suite in ('native','same')
    if native != (a.kernel is None):
        parser.error('pass zImage only for pair, count or reset')
    a.folder.mkdir(mode=0o700)
    copyfile(RAM/'guest.py', a.folder/'guest.py')
    (a.folder/'services.sh').write_text(render(a.suite))
    probe = (HERE/'probe.c').read_text()
    if a.suite not in ORDERS:
        header = (HERE/'controls.h').read_text()
        if a.suite == 'same':
            header = header[:header.index('    if(!strcmp(arg,"reset"))')] + header[header.index('    if(!strcmp(arg,"full"))'):]
        (a.folder/'controls.h').write_text(header)
        probe = probe.replace('int main(', '#include "controls.h"\nint main(').replace(
            '    int p=open', '    if(argc==3 && !strcmp(argv[1],"ctl")) return control(argv[2]);\n    int p=open')
    (a.folder/'probe.c').write_text(probe)
    if a.kernel:
        (a.folder/'d16').mkdir()
        copyfile(a.kernel, a.folder/'d16/native')
    print('python3 -B guest.py run:%s:up:write' % ('native' if native else 'd16'))


if __name__ == '__main__':
    main()
