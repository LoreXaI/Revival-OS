"""Run exclusively against a fresh synthetic directory with BusyBox applets."""
from collections import Counter
import hashlib,json,os,shutil,subprocess,sys,tempfile
from pathlib import Path
assert __debug__
bb = Path(sys.argv[1]).resolve(strict=True)
root=Path(__file__).resolve().parent
applet='cat tr grep readlink awk sha256sum cut'.split()
commands={}
coverage={}
with tempfile.TemporaryDirectory(dir=root) as tmp:
    path=Path(tmp)
    for name in ['sh','mkdir','ln',*applet]:
        (path/name).symlink_to(bb)
    for p in ['setup','gate','health-cat','health-read']:
        shutil.copyfile(root/(p+'.sh'),path/(p+'.sh'))
    def run(script, text='1\n'):
        return subprocess.run(['./sh',script+'.sh'],cwd=tmp,env={'PATH':tmp,'LC_ALL':'C'},
                              input=text,capture_output=True,text=True,timeout=10)
    assert run('setup','').returncode==0
    data=path/'mock'
    identity='boot-test\n80\nmd-test\n'+str(data/'sys/block/md0/md/rd0/block')+'\n81\n'+str(data/'sys/block/md0/md/rd1/block')+'\n82'
    key=hashlib.sha256(identity.encode()).hexdigest()
    result='a=407,1000 1 '+key+' passed,good,10 passed,good,20 obs=3210.50,-,0,0,0\n'
    checks={
        'storage': ('sys/block/md0/md/sync_action','repair\n'),
        'thermal-maintenance': ('run/thermal','stop\n'),
        'listener': ('run/revival-lab-smb','12346\n'),
        'clients': ('proc/net/tcp6','0: 12345678:01BD 0 01\n'),
        'kernel': ('sys/kernel/notes','other\n'),
        'carrier': ('sys/class/net/eth0/carrier','0\n'),
        'spurious': ('proc/irq/30/spurious','invalid\n'),
    }
    for variant in ('cat','read'):
        name='health-'+variant
        response=run(name)
        assert response.returncode==0 and response.stdout==result and not response.stderr
        # Diagnostic pass only. Same applets, each invoked by a shell function.
        # Extra printf is deliberately excluded. Avoid concurrent xtrace lines.
        pre='exec 4>calls\n'+''.join(
            f'{tool}() {{ printf "%s\\n" "{tool}" >&4; command {tool} "$@"; }}\n'
            for tool in applet)
        (path/'count.sh').write_text(pre+(path/(name+'.sh')).read_text())
        counted=run('count')
        assert counted.returncode==0 and counted.stdout==result
        commands[variant]=Counter((path/'calls').read_text().splitlines())
        for stage,(file,bad) in checks.items():
            f=data/file
            saved=f.read_text()
            f.write_text(bad)
            out=run(name)
            f.write_text(saved)
            assert out.returncode and out.stdout.startswith(f'a=407,1000 1 fail={stage},'),stage
        # Exercise only missing observations and propagation of command status.
        source=(path/(name+'.sh')).read_text()
        assert source.count('test "$found" = yes\n')==1
        strict=source.replace('test "$found" = yes\n','test "$found" = yes || return 1\n')
        (path/'strict.sh').write_text(strict)
        good=run('strict')
        assert good.returncode==0 and good.stdout==result
        coverage[variant]=[]
        for pid in (2061,12345):
            link=data/f'proc/{pid}/fd/25'
            saved=os.readlink(link)
            link.unlink()
            link.symlink_to('socket:[99]')
            out=run(name)
            explicit=run('strict')
            link.unlink()
            link.symlink_to(saved)
            def classify(r):
                if r.returncode==0 and r.stdout==result:
                    return 'ordinary-reply'
                if r.returncode and r.stdout.startswith('a=407,1000 1 fail=listener,'):
                    return 'listener-stop'
                raise ValueError('unexpected sample')
            assert classify(explicit)=='listener-stop'
            coverage[variant].append(dict(master='production' if pid==2061 else 'private',
                                          original=classify(out),explicit_return=classify(explicit)))
        assert run(name,'?\n').returncode==2
        # A changed digest and stale SMART are rejected upstream by the decoder.
        f=data/'sys/block/md0/md/uuid'
        old=f.read_text()
        f.write_text('other\n')
        out=run(name)
        f.write_text(old)
        assert out.returncode==0 and out.stdout!=result
        f=data/'run/revival-storage-health/protection-input'
        old=f.read_text()
        f.write_text(old.replace('3200','1410'))
        out=run(name)
        f.write_text(old)
        assert out.returncode==0 and 'passed,good,1800 ' in out.stdout
    assert commands['cat']==commands['read']+Counter(cat=11)
    assert commands['cat']['readlink']==36
    print(json.dumps(dict(commands=commands,verified_variants=2,negative_cases_per_variant=8,fd_observation=coverage,
                     deferred_to_host_per_variant=2,process_creations=None),indent=2,sort_keys=True))
