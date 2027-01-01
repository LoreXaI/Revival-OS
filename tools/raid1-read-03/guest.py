"""Private ARM926 on loopback only, reusing RAID1-OPT and OPT-02 fixtures."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys

HERE = Path(__file__).resolve().parent
LAB = Path(os.environ.get("R", HERE.parents[1]))/"out"
SIM = LAB/"worktrees/kirkwood-sim/tools/kirkwood-sim"
P1 = LAB/"lab-results/smart-final-01/c/combined-8/candidate.ext4"
P1_ID = "464d73db847e8dc7cf052d7cfb195f2ac49827eff6c28b15b79bf20a881fdd4a"

def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def stage(kernel, dest, plan):
    if not __debug__ or digest(P1)!=P1_ID:
        raise ValueError('require bound p1 and active fixture assertions')
    src = SIM/'opt02phy/ram/guest.py'
    assert digest(src)=='2f8cdd1fe10ccb1b145d27b8c857cf213ed9b64dbc9cc3b88f1712e50099a39b'
    s=src.read_text()
    def change(a,b):
        nonlocal s
        assert s.count(a)==1,a
        s=s.replace(a,b)
    change("p=b.inputs(lab,work)", """initial = HERE/'baseline'
k = initial/'build/linux-6.12.119/arch/arm/boot'
k.mkdir(parents=True)
(k/'zImage').write_bytes((lab/'lab-results/raid1-opt-02/c/kit/native').read_bytes())
p=b.inputs(lab,initial)
p['root_md']=lab/'lab-results/smart-final-01/c/combined-8/candidate.ext4'
assert b.sha(p['root_md'])=='%s'
saved=l.exact
def isolated(binary, opts, **kwargs):
    assert opts[opts.index('-nic')+1]=='none'
    opts[opts.index('-m')+1]='256'
    return saved(binary,opts,**kwargs)
l.exact=isolated""" % P1_ID)
    change("    orig=g.read_text()", """    orig=g.read_text()
    assert orig.count('opt=--bitmap=none')==1 and 'opt01.synthetic=1' in orig
    orig=orig.replace('opt=--bitmap=none','opt="--bitmap=none --assume-clean"')
    orig=orig.replace('lazy_itable_init=0,lazy_journal_init=0','nodiscard,lazy_itable_init=0,lazy_journal_init=0')
    orig=orig.replace('    clean_check check\\n    clean_check repair','    wait_done')
    g.write_text(orig)
    for mod in (HERE/'d16').glob('*.ko'):
        (kit/mod.name).write_bytes(mod.read_bytes())""")
    change('disk(file,324*b.M,parts[:-1]+[(0xfd,2048,640*1024)])',
           'disk(file,6148*b.M,parts[:-1]+[(0xfd,2048,6144*2048)])')
    change("suite in ('streambig','rabig') else disk","suite == 'write' else disk")
    change("suite in ('streambig','rabig') else l.exact","suite == 'write' else l.exact")
    change("timeout=300","timeout=750")
    if plan=='keeper':
        change("    for mod in (HERE/'d16').glob('*.ko'):", """    subprocess.run([p['cc'],'-O2','-static','-Wall','-Wextra','-Werror',HERE/'hold.c','-o',kit/'hold'],check=True)
    (HERE/'hold').write_bytes((kit/'hold').read_bytes())
    for mod in (HERE/'d16').glob('*.ko'):""")
    dest.mkdir(mode=0o700)
    if plan=='keeper':
        shutil.copyfile(HERE/'hold.c',dest/'hold.c')
    kit=dest/'d16'
    kit.mkdir()
    for f in ('native','sunrpc.ko','grace.ko','lockd.ko','nfsd.ko','nfs.ko','nfsv3.ko'):
        shutil.copyfile(kernel/f,kit/f)
    (dest/'guest.py').write_text(s)
    shutil.copyfile(HERE/'probe.c',dest/'probe.c')
    local,nfs=[],[]
    def dose(mode,ra=128,kib=270336,block=128):
        return f'{mode} {ra} {kib} {block}'
    if plan in ('cache','less'):
        if plan=='less':
            (dest/'guest.py').write_text(s.replace("'-m')+1]='256'","'-m')+1]='160'"))
        probe=(dest/'probe.c').read_text().replace('static void scan(', (HERE/'cache.inc').read_text()+'\nstatic void scan(')
        probe=probe.replace('    for(unsigned p=0; p<total;){','''    reclaim(0);
    for(unsigned p=0; p<total;){''').replace('        p+=request;', '''        p+=request;
        if (!(p%(8*M))) {
            if (getenv("RELEASE_CLIENT"))
                OK(!posix_fadvise(f,BEGIN+p-8*M,8*M,POSIX_FADV_DONTNEED));
            reclaim(p/1024);
        }''')
        (dest/'probe.c').write_text(probe)
        nfs=[dose(3),dose(3)]
    elif plan=='long':
        local=[dose(i) for i in [3,4]]
        nfs=[dose(i) for i in [4,3]]
    elif plan=='one':
        nfs=[dose(3),dose(4)]
    elif plan=='keeper':
        local=[dose(4,128,24576)]
    elif plan in ('http','webback'):
        probe=(dest/'probe.c').read_text().replace('int main(', (HERE/'http.inc').read_text()+'\nint main(')
        (dest/'probe.c').write_text(probe.replace('    scan(f,mode,',
            '    if (!strcmp(argv[1],"http")) http(mode); else scan(f,mode,'))
    elif plan=='dual':
        probe=(dest/'probe.c').read_text().replace('int main(', (HERE/'dual.inc').read_text()+'\nint main(')
        (dest/'probe.c').write_text(probe.replace('    int mode=atoi(argv[2]);',
            '    if (atoi(argv[4])==1) { dual(); return 0; }\n    int mode=atoi(argv[2]);'))
        local=[dose(4,128,1)]
    elif plan=='edge':
        local=[dose(4,128,0)]
    elif plan in ('stress','tight','severe'):
        probe=(dest/'probe.c').read_text().replace('int main(', (HERE/'stress.inc').read_text()+'\nint main(')
        if plan=='tight':
            probe=probe.replace('190*M','220*M').replace('anon_mib=190','anon_mib=220')
        if plan=='severe':
            probe=probe.replace('190*M','228*M').replace('anon_mib=190','anon_mib=228')
        probe=probe.replace('    int mode=atoi(argv[2]);','''    switch (atoi(argv[4])) {
    case 1: stress(); break;
    case 2: pressure(); break;
    case 3: fault(); break;
    default: return 1;
    }
    OK(!close(fd) && !close(ctl));
    puts("PASS-CONTENT");
    return 0;
    int mode=atoi(argv[2]);''')
        (dest/'probe.c').write_text(probe)
    elif plan=='blocks':
        local=[dose(i,128,96*1024,block) for block in (64,1024) for i in [0,3,4]]
        probe=(dest/'probe.c').read_text().replace('#define COUNT 32768','#define COUNT 262144')
        probe=probe.replace('block==131072','block==131072 || block==1048576')
        probe=probe.replace('    fill(offset);','    for(unsigned i=0;i<len/4;i++) ref[i]=((offset/4+i)*2654435761u)^0x5aa5c39eu;')
        (dest/'probe.c').write_text(probe)
    elif plan=='cut':
        local=[dose(i,128,kib,64) for kib in (16704,16832,17024) for i in [0,3,4]]
    elif plan=='refs':
        local=[dose(0,ra) for ra in [128,256,512,1024]]+[dose(1)]
        nfs=[dose(0),dose(0,512)]
    elif plan=='reverse':
        local=[dose(4),dose(3)]
        nfs=[dose(3),dose(4)]
    elif plan=='short':
        local=[dose(mode,ra,kib,64) for kib in (16384,16576) for mode,ra in
               [(0,128),(0,256),(0,512),(0,1024),(3,128),(1,128),(4,128)]]
    else:
        raise ValueError(plan)
    template=(HERE/'run.sh').read_text()
    if plan in ('http','webback'):
        web=(HERE/'http.sh').read_text()
        if plan=='webback':
            web=web.replace('run_dose http 0 ', 'run_dose http X ').replace(
                'run_dose http 4 ', 'run_dose http 0 ').replace('run_dose http X ', 'run_dose http 4 ')
        template=template.replace('@LOCAL@',web)
    if plan=='keeper':
        template=template.replace('@LOCAL@', (HERE/'keeper.sh').read_text()+'\n@LOCAL@')
    if plan in ('stress','tight','severe'):
        template=template.replace('@LOCAL@',(HERE/'stress.sh').read_text())
    if plan in ('one','less','cache'):
        template=template.replace(' -t -U 2',' -t -U 1').replace('threads")" = 2','threads")" = 1')
    for key,items in [('local',local),('nfs',nfs)]:
        lines=[]
        for i,x in enumerate(items):
            if key=='nfs' and i:
                lines += ['umount /tmp/nfs-read', 'rpc.nfsd 0', 'sleep 0.3',
                          'echo '+x.split()[1]+' > "$ra"', 'echo 262144 > "$block"',
                          'rpc.nfsd -H 127.0.0.1 -V 3 -t -U '+('1' if plan in ('one','less','cache') else '2'),
                          next(v for v in template.splitlines() if v.startswith('/sbin/mount.nfs ')),
                          next(v for v in template.splitlines() if 'rsize=262144' in v)]
            if i and plan in ('cache','less'):
                lines.append('export RELEASE_CLIENT=1')
            lines.append('run_dose '+key+' '+x)
        template=template.replace('@'+key.upper()+'@','\n'.join(lines))
    (dest/'services.sh').write_text(template)
    os.environ['G']=str(LAB/'worktrees/raid1-opt-02/tools/raid1-opt-02/guest')
    with (dest/'log').open('x') as out:
        sp.run([sys.executable,'-B','guest.py','run:d16:up:write'],cwd=dest,stdout=out,stderr=sp.STDOUT,check=True)
    text=(dest/'run/console').read_text(errors='replace')
    assert text.count('PASS-CONTENT')==(3 if plan in ('stress','tight','severe','http','webback') else len(nfs)+len(local))
    assert 'PASS-READ03' in text and 'FINISH rc=0' in text
    print(plan, digest(dest/'run/console'))

if __name__=='__main__':
    os.umask(0o077)
    stage(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), sys.argv[3])
