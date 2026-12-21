# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded local mock tests. Optional original decoder and ARM user mode."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import select
import shutil
import subprocess as sp
import tempfile

import extract

ROOT = Path(__file__).resolve().parent
KEY = extract.KEY
SAMPLE_HASH = 'ee7a2add6e7b2bb9ad5aec85510b747b849f60dcc36c5831d1d7108264c94fbc'
SHELL_HASH = '790e5dd25362ca0b1cf92924d1eaebd7ffc9438e596df47cae93736cefba688a'
STAT, UP, INTR, SPUR = map(Path, ('proc/self/stat','proc/uptime','proc/interrupts','proc/irq/30/spurious'))
U64 = (1 << 64) - 1
SAMPLE = (2000, 11, 23, 0, 0)
SEQUENCE = b'1\n2\n'
if not __debug__:
    raise RuntimeError("run without -O")


def sample(cs, count, spurious, unhandled, last, pid=407):
    stamp = f'{cs//100}.{cs%100:02}'
    STAT.write_text(f'{pid} (guard ) test) S ' + '0 '*18 + '1000 0 0\n')
    UP.write_text(f'{stamp} 2.50\n')
    INTR.write_text(f'        CPU0\n 25: 2     irq dma0\n 30: {count:10d} orion  11 Level     eth0\nErr: 0\n')
    SPUR.write_text(f'count {spurious}\nunhandled {unhandled}\nlast_unhandled {last} ms\n')
    return f'{stamp},{count},{spurious},{unhandled},{last}'


def response(n, observation):
    return (('a=407,1000 ' if n == 1 else '') + f'{n} {KEY} obs={observation}\n').encode()


def stream(argv, rows, originals, reason=None):
    out = []
    if originals:
        g, q = originals
        anchors = {}
        decoder = q['decoder'](g['decode'], anchors)
        baseline = g['Sample'].parse('19.00,10,0,0,0', 'irq')
        previous = None
    with sp.Popen(argv, stdin=sp.PIPE, stdout=sp.PIPE) as p:
        try:
            for i, row in enumerate(rows, 1):
                obs = sample(*row)
                p.stdin.write(f'{i}\n'.encode())
                p.stdin.flush()
                assert select.select([p.stdout], [], [], 3)[0]
                line = p.stdout.readline(257)
                assert line == response(i, obs) and len(line) <= 256, (i, line)
                out.append(line)
                if originals:
                    previous, event = decoder(line[:-1], 'irq', i, KEY, baseline, previous)
                    assert anchors == {'irq': (407, 1000)}
                    assert event.get('failure') == (reason if i == len(rows) else None)
                    if reason is None and i > 1:
                        assert event['irq_delta'] == row[1] - rows[i-2][1]
                        assert event['elapsed_cs'] == row[0] - rows[i-2][0]
            p.stdin.close()
            assert p.wait(timeout=3) == 0 and not p.stdout.read()
        finally:
            if p.poll() is None:
                p.kill()
    return b''.join(out)


def late_failure(argv, originals):
    obs = sample(*SAMPLE)
    with sp.Popen(argv, stdin=sp.PIPE, stdout=sp.PIPE) as p:
        try:
            p.stdin.write(b'1\n')
            p.stdin.flush()
            assert select.select([p.stdout], [], [], 3)[0]
            line = p.stdout.readline(257)
            assert line == response(1,obs)
            SPUR.unlink()
            p.stdin.write(b'2\n3\n')
            p.stdin.close()
            assert p.wait(timeout=3) == 1
            reply = p.stdout.read()
            assert reply == b'2 fail=spurious,1\n'
            if originals:
                g, q = originals
                anchors = {}
                decode = q['decoder'](g['decode'],anchors)
                baseline = g['Sample'].parse('19.00,10,0,0,0', 'irq')
                prev, _ = decode(line[:-1], 'irq', 1, KEY, baseline, None)
                _, event = decode(reply[:-1], 'irq', 2, KEY, baseline, prev)
                assert event == dict(failure='remote-spurious',remote_rc=1)
        finally:
            if p.poll() is None:
                p.kill()


def call(argv, data=b'1\n'):
    p = sp.run(argv, input=data, capture_output=True, timeout=3)
    return p.returncode, p.stdout


def exercise(probe, shell, originals, rows):
    sample(*SAMPLE)
    assert call(probe, b'') == (0,b'')
    data = stream(probe, rows, originals)
    assert data == stream(shell, rows, originals)
    print(f'PASS {len(rows)} translated samples, byte-exact shell, stream {hashlib.sha256(data).hexdigest()}')
    scenarios = [
        ((2100,5511,0,0,0), None), ((2001,66,23,0,0), None),
        ((2100,5512,0,0,0),'irq-rate-limit'), ((2001,67,0,0,0),'irq-rate-limit'),
        ((2000,11,0,0,0),'nonadvancing-uptime'),
        ((2100,10,0,0,0),'irq-counter-regression'),
        ((2100,12,0,1,0),'unhandled-one-observed'),
        ((2100,12,0,2,0),'unhandled-increased'),
        ((2100,12,0,0,23),'last-unhandled-changed')]
    for row, reason in scenarios:
        args = [SAMPLE, row]
        assert stream(probe,args,originals,reason) == stream(shell,args,originals,reason)
    print(f'PASS {len(scenarios)} pairs, shell bytes' + (', host decoder' if originals else ''))
    obs = sample(*SAMPLE)
    first = response(1,obs)
    bad_seq = [b'\n',b'-1\n',b'1x\n',b'1',b'1\x00\n',b'4'*60+b'\n',b'0\n',b'01\n',b'2\n',
               b'1\r\n', b'18446744073709551616\n']
    for data in bad_seq:
        assert call(probe, data) == (2, b'')
    for data in (b'1\n',b'3\n',b'02\n',b'2'):
        assert call(probe, b'1\n'+data) == (2,first)
    args = [['irq','030',KEY], ['irq','-1',KEY], ['irq','30',KEY[:-1]], ['other','30',KEY],
            ['irq','4294967296',KEY],['irq','30',KEY.upper()], ['irq'], []]
    for fields in args:
        assert call(probe[:-3]+fields) == (2,b'')
    print(f'PASS {len(bad_seq)+4} invalid sequences, {len(args)} invalid commands')
    for path, stage, variants in [
        (UP,'uptime',['11.0 0.0\n','1.00','-1.10 0.00\n','20.00\n','20.00 2.00\n2\n',
                      '20.00 2.00 stray\n','20.00 2.00\x00\n']),
        (INTR,'interrupts',['CPU0\n','CPU0 CPU1\n30: 1 1 eth0\n','CPU0\n30: 1 eth0\n30: 2 eth0\n',
                            'CPU0\n30: 1 eth1\n','CPU0\n30: nan eth0\n',
                            f'CPU0\n30: {U64+1} eth0\n','CPU0\n30: 1 eth1\n30: 2 eth0\n',
                            'CPU0\n30: 1 eth0\n' + 'x'*1024+'\n','CPU0\n30: 1 eth0']),
        (SPUR,'spurious',['count 1\nunhandled 0\n','count 0\nunhandled 0\nlast_unhandled 1 s\n',
                          'count -1\nunhandled 0\nlast_unhandled 0 ms\n',
                          'count 1\nunhandled 0\nlast_unhandled 0 ms\nfoo\n',
                          f'count 1\nunhandled {U64+1}\nlast_unhandled 0 ms\n'])]:
        for value in [None,*variants]:
            sample(*SAMPLE)
            if value is None:
                path.unlink()
            else:
                path.write_text(value)
            rc, wire = call(probe,SEQUENCE)
            assert (rc, wire) == (1,f'a=407,1000 1 fail={stage},1\n'.encode())
            if originals:
                g, q = originals
                _, event = q['decoder'](g['decode'],{})(wire[:-1],'irq',1,KEY,None,None)
                assert event == dict(failure='remote-'+stage,remote_rc=1)
        print(f'PASS {len(variants)+1} invalid {stage} inputs')
    sample(*SAMPLE)
    valid = STAT.read_text()
    for bad in ['407 (guard) S 0\n', valid + 'extra\n', valid.replace('407','408'),
                valid.replace('1000','0'), valid.replace('1000',str(U64)), valid.rstrip()]:
        STAT.write_text(bad)
        assert call(probe) == (1, b'')
    worst = sample(10**20-1,U64,U64,U64,U64)
    STAT.write_text(valid.replace('1000','9'*19))
    expected = response(1,worst).replace(b'407,1000',b'407,'+b'9'*19)
    assert len(expected) <= 256 and call(probe) == (0,expected)
    late_failure(probe, originals)
    print('PASS 6 invalid anchors, wide counters, clean EOF and stop after input vanished')


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--trace', action='store_true', help='host only, count process creations')
    cli.add_argument('--scripts', type=lambda s: Path(s).resolve(), nargs=3)
    cli.add_argument('--session', type=lambda s: Path(s).resolve())
    cli.add_argument('--arm', nargs=2, metavar=('CC','QEMU_ARM'))
    args = cli.parse_args()
    if args.trace and args.arm:
        cli.error('host tracing only')
    tracer = shutil.which('strace') if args.trace else None
    if args.trace and not tracer:
        cli.error('strace missing')
    originals = None
    shell_text = extract.pinned(ROOT/'reference.sh', SHELL_HASH)
    dataset = extract.pinned(ROOT/'samples.json', SAMPLE_HASH)
    if args.scripts:
        native, g, q = extract.reference(args.scripts)
        assert native == shell_text
        assert g['IRQ_LIMIT']==5500 and g['TIMINGS']['irq']==(1,3,8)
        originals = (g, q)
    if args.session:
        assert extract.series(args.session) == dataset
    rows = [(321050+t, 10000+n, c, u, last)
            for t,n,c,u,last in json.loads(dataset)['samples']]
    assert len(rows)==34
    bb = Path(shutil.which('busybox')).resolve()
    cc, emu = (tuple(str(Path(shutil.which(x)).absolute()) for x in args.arm)
               if args.arm else ('cc',None))
    flags = [cc,'-std=c11','-O2','-Wall','-Wextra','-Werror','-D_FORTIFY_SOURCE=2',
             '-fstack-protector-strong', str(ROOT/'irq.c')]
    if emu:
        flags.append('-static')
    with tempfile.TemporaryDirectory(dir=ROOT) as folder:
        os.chdir(folder)
        os.environ.update(TMPDIR=folder, LC_ALL='C')
        for path in (STAT, SPUR):
            path.parent.mkdir(parents=True)
        for opts in ([],['-DIRQ_EMBED']):
            sp.run(flags+opts+['-fsyntax-only'],check=True)
        sp.run(flags+['-DIRQ_FIXTURE','-o','probe'],check=True)
        argv = ([emu,'-cpu','arm926'] if emu else [])+['./probe','irq','30',KEY]
        Path('awk').symlink_to(bb)
        os.environ['PATH']=folder
        exercise(argv,[bb,'sh',ROOT/'reference.sh'], originals, rows)
        if tracer:
            log = Path('trace')
            stream([tracer, '-f', '-qq', '-e', 'trace=clone,clone3,fork,vfork',
                    '-o', str(log), *argv], rows, originals)
            assert not log.read_bytes()
            print('PASS no clone/clone3/fork/vfork in fixture')


if __name__ == '__main__':
    main()
