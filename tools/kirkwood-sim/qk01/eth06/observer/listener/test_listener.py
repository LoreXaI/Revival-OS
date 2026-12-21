"""Python3 + C11 host replay using synthetic records. No live sources."""
from pathlib import Path
from tempfile import TemporaryDirectory
import os, subprocess as sp, sys
from listener_fixture import create_listener, process, tcp, PRIVATE, PROD, LIB, ALIAS

HERE=Path(__file__).resolve().parent
fd=Path(sys.argv[1]).resolve(strict=True)
base=['12345678','/run/revival-idle.XXXXXX','2061:3716:2227','12345:123456:123456','64']
count=0

def check(label,expected,mutate=None,config=None):
    global count
    with TemporaryDirectory(dir=tmp) as path:
        root=Path(path)/'fixture'
        create_listener(root)
        (root/'.synthetic-listener').touch()
        args=base.copy()
        if config is not None:
            i,new=config
            args[i]=new
        if mutate is not None:
            mutate(root)
        rc=sp.run([exe,*args],cwd=path,timeout=3).returncode
        assert rc==expected,(label,rc,expected)
        count+=1
        print(label,['ok','listener-stop','clients-stop'][rc])

def replace(name,new):
    def edit(root):
        f=root/name
        f.unlink()
        f.symlink_to(new)
    return edit

def change(name,value):
    return lambda r:(r/name).write_text(value)

def append(name,value):
    def edit(root):
        with (root/name).open('a') as f:
            f.write(value)
    return edit

with TemporaryDirectory(dir=HERE) as tmp:
    exe=Path(tmp)/'test'
    sp.run(['cc','-std=c11','-O1','-Wall','-Wextra','-Werror','-pedantic',
            '-D_FORTIFY_SOURCE=2','-I',fd,'listener.c','listener_test.c',
            fd/'listener_fd.c','-o',exe],cwd=HERE,env={**os.environ,'TMPDIR':tmp},check=True)
    check('nominal',0)
    check('v4-only',0,lambda r:(r/'proc/net/tcp6').unlink())
    check('get',0,append('proc/net/tcp',tcp('05A5','01',9500)))
    check('v6-get',0,append('proc/net/tcp6',tcp('05A5','01',9500,32)))
    check('timewait',0,append('proc/net/tcp',tcp('01BD','06',0)))
    check('v4-managed-client',2,append('proc/net/tcp',tcp('01BD','01')))
    check('v6-managed-client',2,append('proc/net/tcp6',tcp('01BD','01',17,32)))
    check('v6-incomplete',2,append('proc/net/tcp6','0: 12345678:01BD 0 01\n'))
    check('duplicate-managed',1,append('proc/net/tcp',tcp()))
    check('duplicate-private',1,append('proc/net/tcp',tcp('05A5',inode=123456)))
    check('tcp-short',1,append('proc/net/tcp','0: 12345678:01BD 0\n'))
    check('tcp-truncated',1,append('proc/net/tcp','0: '+'x'*2000+'\n'))
    check('tcp-lines',1,append('proc/net/tcp',tcp('0001')*4096))
    check('tcp-missing',1,lambda r:(r/'proc/net/tcp').unlink())
    check('other-address',0,append('proc/net/tcp',tcp(addr='87654321')))
    check('private-client-not-listener',1,change('proc/net/tcp',tcp()+tcp('05A5','01',123456)))
    check('no-private',1,change('proc/net/tcp',tcp()))
    check('no-managed',1,change('proc/net/tcp',tcp('05A5',inode=123456)))
    check('budget-exact',0,config=(4,'16'))
    for i,(arg,value) in enumerate([(0,'1234567a'),(0,'11111111'),(1,'/run/revival-idle.xxx..x'),
            (1,'/run/revival-idle.abcdef'),(2,'2061:03716:2227'),(2,'2061:3716:123456'),
            (2,'2061:3716:987'),(2,'2061:3717:2227'),(3,'12345:123456:123457'),
            (3,'12345:123457:123456'),(3,'12345:123456:18446744073709551616'),
            (3,'12345:123456:0'),(3,'12345:123456:123456:'),(4,'15'),(4,'0'),(4,'1025')]):
        check('bad-config-'+str(i),1,config=(arg,value))
    check('pid-file',1,change('run/revival-smb/managed.pid','2062\n'))
    check('multiple-pids',1,change('run/revival-smb/managed.pid','2061\n2061\n'))
    check('comm',1,change('proc/12345/comm','smbd\n'))
    check('map',1,change('proc/12345/maps','other\n'))
    check('versioned-lib',0,change('proc/12345/maps',LIB+'.40.0\n'))
    check('maps-overflow',1,change('proc/12345/maps',('x'*2000+'\n')*525+LIB+'\n'))
    for pid in ('2061','12345'):
        check('exe-'+pid,1,replace('proc/'+pid+'/exe','wrong-exe'))
        check('fd-'+pid,1,replace('proc/'+pid+'/fd/25','socket:[99]'))
        check('stat-'+pid,1,change('proc/'+pid+'/stat','invalid\n'))
        check('pid-gone-'+pid,1,lambda r:(r/('proc/'+pid)).rename(r/'gone'))
    check('private-wrong-group',1,lambda r:process(r,901,'worker',901,12346,PRIVATE))
    check('private-argv0',1,lambda r:process(r,901,'worker',901,12346,'/bin/a',b'/bin/revival-lab-smb\0'))
    check('private-truncated',1,lambda r:process(r,901,ALIAS,901,12346,'/bin/a',b'x\0/bin/revival-lab-smb\0'))
    check('managed-comm',1,lambda r:process(r,901,'smbd',12345,12346,'/bin/other'))
    check('managed-exe',1,lambda r:process(r,901,'worker',12345,12346,PROD))
    check('managed-argv0',1,lambda r:process(r,901,'worker',12345,12346,'/bin/a',b'/a/smbd\0'))
    check('private-worker',0,lambda r:process(r,901,'renamed ) case',12345,12346,PRIVATE))
    check('daemon',0,lambda r:process(r,901,'worker',441,4000,'/bin/other'))
    check('kernel-task',0,lambda r:process(r,901,'worker',0,0,None))
    check('unreadable-child',1,lambda r:(r/'proc/12346/stat').unlink())
    check('incomplete-child',1,lambda r:(r/'proc/2062/cmdline').unlink())
    check('thread-exe-missing',1,lambda r:(r/'proc/2062/exe').unlink())
    check('symlink-pid',1,lambda r:(r/'proc/561').symlink_to('12345'))
    check('large-argv0',1,lambda r:(r/'proc/2062/cmdline').write_bytes(b'x'*4100))
    check('large-argv2',0,lambda r:(r/'proc/2062/cmdline').write_bytes(b'smbd\0-c\0'+b'x'*6500))
    check('ambiguous-alias',1,lambda r:(r/'proc/12346/cmdline').write_bytes(b'x\0'+b'x'*1200))
    check('ambiguous-first',1,lambda r:(r/'proc/2062/cmdline').write_bytes(b'x'*1023))
    check('other-alias',0,lambda r:process(r,901,ALIAS,451,12346,'/bin/a',b'x\0/bin/not-smb\0'))
    check('non-master-kernel',1,lambda r:process(r,901,'smbd',12345,0,None))
    print('passed',count)
