"""Offline byte comparison with the frozen shell body and original host decoder."""
from pathlib import Path
import ast, hashlib, os, runpy, subprocess as sp, sys, tempfile

base, guard, quiet = map(Path, sys.argv[1:])
pins = ['971bb94d2d8b577cd67d16a646252ce52abe50e4247dc490bb283b299087bc15',
        '9cc02c5bc0c6ea14bcc00c8c8e5138145b23cef09dea207d0185e67078460996',
        '8d8d622eb4817c6225cfb1554335d76804c3d0a7d3f78743ae3e9b45262309ed']
for p,h in zip((base,guard,quiet),pins):
    assert hashlib.sha256(p.read_bytes()).hexdigest() == h
g = runpy.run_path(str(guard))
q = runpy.run_path(str(quiet))
assert g['IRQ_LIMIT']==5500 and g['TIMINGS']['irq']==(1,3,8)
# Only extract the command assignment, no import of the private runner.
fn = next(n for n in ast.parse(base.read_bytes()).body if isinstance(n,ast.FunctionDef)
          and n.name == 'irq_guard')
key = 'a'*64
from types import SimpleNamespace
ctx={'key':key,'vector':30,'guard':SimpleNamespace(**g)}
exec(compile(ast.Module(body=[fn.body[1]],type_ignores=[]),'fixture','exec'),ctx)
cmd = (q['HEADER']+ctx['cmd']).replace('/proc/$$/stat','proc/self/stat').replace('$$','407')
cmd = cmd.replace('/proc/', 'proc/')
assert '/proc/' not in cmd
root = Path(__file__).resolve().parent
with tempfile.TemporaryDirectory(dir=root) as td:
    os.chdir(td)
    flags = ['cc','-std=c11','-O2','-Wall','-Wextra','-Werror','-D_FORTIFY_SOURCE=2',
             '-fstack-protector-strong', str(root/'irq.c')]
    sp.run(flags+['-fsyntax-only'],check=True)
    sp.run(flags+['-DIRQ_EMBED','-fsyntax-only'],check=True)
    sp.run(flags+['-DIRQ_FIXTURE','-o','probe'],check=True)
    argv = ['./probe','irq','30',key]
    stat, up, irq, spu = map(Path,['proc/self/stat','proc/uptime','proc/interrupts','proc/irq/30/spurious'])
    for p in (stat,spu):p.parent.mkdir(parents=True)
    def sample(t, n, c=0, u=0, l=0):
        stat.write_text('407 (guard ) test) S '+'0 '*18+'1000 0 0\n')
        up.write_text(t+' 2.50\n')
        irq.write_text('        CPU0\n 25: 2     irq dma0\n 30: '+str(n)+' orion  11 Level     eth0\nErr: 0\n')
        spu.write_text(f'count {c}\nunhandled {u}\nlast_unhandled {l} ms\n')
    def one(a=argv, raw=b'1\n'):
        return sp.run(a,input=raw,capture_output=True,timeout=3)
    sample('20.00', 11)
    assert one(raw=b'').returncode == 0
    assert one(raw=b'1\n2\n').stdout == one(['sh','-c',cmd],b'1\n2\n').stdout
    baseline=g['Sample'].parse('19.00,10,0,0,0','irq')
    def series(seq, failure=None):
        anchors={}
        decoder=q['decoder'](g['decode'],anchors)
        old=None
        with sp.Popen(argv,stdin=sp.PIPE,stdout=sp.PIPE) as p:
            for i, args in enumerate(seq,1):
                sample(*args)
                p.stdin.write(f'{i}\n'.encode());p.stdin.flush()
                raw=p.stdout.readline()
                assert raw.endswith(b'\n') and len(raw)<=256
                old,row=decoder(raw[:-1],'irq',i,key,baseline,old)
                assert anchors == {'irq':(407,1000)}
                assert row.get('failure')==(failure if i==len(seq) else None), row
            p.stdin.close()
            assert p.wait(timeout=2)==0
        return row
    first=('20.00',11,23)
    good=series([first,('21.00',5511)])
    assert good['irq_per_s']==5500 and good['count_decreased']
    for args,why in [(('21.00',5512),'irq-rate-limit'),(('20.00',11),'nonadvancing-uptime'),
                     (('21.00',10),'irq-counter-regression'),(('21.00',12,0,1),'unhandled-one-observed'),
                     (('21.00',12,0,0,23),'last-unhandled-changed')]:
        series([first,args],why)
    sample(*first)
    for invalid in [b'\n',b'-1\n',b'1x\n',b'1',b'1\x00\n',b'4'*60+b'\n']:
        bad=one(raw=invalid)
        assert bad.returncode==2 and not bad.stdout
    for badargv in [['irq','030',key], ['irq','-1',key], ['irq','30',key[:-1]], ['other','30',key]]:
        assert one(['./probe',*badargv]).returncode==2
    for p, why, variants in [
        (up,'uptime',['11.0 0.0\n','1.00','-1.10 0.0\n']),
        (irq,'interrupts',['CPU0\n','CPU0 CPU1\n30: 1 1 eth0\n','CPU0\n30: 1 eth0\n30: 2 eth0\n',
            'CPU0\n30: 1 eth1\n','CPU0\n30: nan eth0\n','CPU0\n30: 18446744073709551616 eth0\n']),
        (spu,'spurious',['count 1\nunhandled 0\n','count 0\nunhandled 0\nlast_unhandled 1 s\n',
            'count -1\nunhandled 0\nlast_unhandled 0 ms\n'])]:
        for value in [None,*variants]:
            sample(*first)
            if value is None: p.unlink()
            else: p.write_text(value)
            bad=one(raw=b'1\n2\n')
            assert bad.returncode == 1
            assert bad.stdout == f'a=407,1000 1 fail={why},1\n'.encode(),bad
            _,row=q['decoder'](g['decode'],{})(bad.stdout[:-1],'irq',1,key,baseline,None)
            assert row==dict(failure='remote-'+why,remote_rc=1)
    sample(*first)
    stat.write_text('407 (guard) S 0\n')
    bad=one()
    assert bad.returncode==1 and not bad.stdout
    print('PASS shell bytes x2, anchored decoder, persistent boundary 5500/s, 5 host stops')
    print('PASS 15 proc failure replies, 6 bad frames, 4 invalid commands, short anchor, EOF')
