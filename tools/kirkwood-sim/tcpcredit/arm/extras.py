"""Equivalent lower bound for isolated C2 and mechanism-only min/max checks."""
from pathlib import Path
import subprocess

from patch import HERE, once, transform


def credit(direct):
    src = (HERE/'credit.inc').read_text()
    if not direct:
        return src
    return src.split('#ifdef TCP_CREDIT_TRACE')[0] + (HERE/'direct.inc').read_text()


def variant(name, data, mode):
    if mode == 'trace':
        mode = 'dual'
    if mode != 'direct':
        return transform(name, data, mode)
    return once(transform(name, data, 'c2'), credit(False), credit(True))


def test(work, mode, cross, qemu):
    if mode in ('trace','ref'):
        return
    ci = int(mode in ('dual','c1'))
    co = int(mode != 'c1')
    lines = f'#define TC_ALLOW_C1 {ci}\n#define TC_ALLOW_C2 {co}\n'
    # Shared includes followed by the two actual function bodies in one TU.
    pre, both = credit(mode == 'direct').split('#ifdef TC_INPUT\n')
    inp, out = both.rsplit('#else\n',1)
    out = out.rsplit('#endif\n',1)[0]
    (work/'helpers.h').write_text(lines+pre+inp+out)
    values = []
    for cc, runner in [('cc',[]), (cross+'gcc',[qemu,'-cpu','arm926'])]:
        dest = work/('arm' if runner else 'host')
        flags = ['-march=armv5te', '-marm', '-static'] if runner else []
        subprocess.run([cc,'-Wall','-Werror','-Os',*flags,'-I',work,HERE/'fixture.c','-o',dest], check=True)
        values.append(subprocess.check_output([*runner,dest],text=True).strip())
    if values != ['2400','2400']:
        raise ValueError(values)
    return int(values[0])
