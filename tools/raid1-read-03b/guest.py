"""Extend the pinned READ-03 disposable RAID1 guest in memory."""
import sys
import os
from pathlib import Path
import tempfile

HERE = Path(__file__).resolve().parent
OLD = HERE.parent/'raid1-read-03'
VM = """grep -E '^(nr_(free_pages|inactive_file|active_file|dirty|writeback)|workingset_refault_file|pgscan_kswapd|pgscan_direct|allocstall_[a-z]+|oom_kill) ' /proc/vmstat
    grep 'NET_[RT]X:' /proc/softirqs
    grep '^Tcp:' /proc/net/snmp"""
def once(t,a,b):
    if t.count(a)!=1:
        raise ValueError(a)
    return t.replace(a,b)

def run(kernel, dest, case):
    modes=[(0,128),(0,512),(3,128),(4,128),(5,128),(6,128)]
    script=(OLD/'guest.py').read_text()
    runner=(OLD/'run.sh').read_text()
    runner=runner.replace("    grep '^cpu ' /proc/stat","    "+VM+"\n    grep '^cpu ' /proc/stat")
    probe=(OLD/'probe.c').read_text()
    plan='long'
    local,nfs=[],[]
    def doses(items,k=270336,bs=128):
        return [f'{m} {ra} {k} {bs}' for m,ra in items]
    if case=='qualify':
        local=doses([(0,128),(0,512),(3,128),(8,128),(0,128)])
        probe=probe.replace('264*M','544*M').replace('266*M','546*M')
        local+=doses([(8,128)],16384,64)
        local+=doses([(0,128),(8,128),(3,128),(0,512),(0,128)],544*1024)
        nfs=doses([(0,128),(3,128),(8,128),(0,128),(8,128),(3,128),(0,128)])
    elif case in ('mini','flip'):
        pairs=[(0,128),(3,128),(8,128),(0,128)]
        nfs=doses(pairs if case=='mini' else pairs[::-1])
        if case=='mini':
            local=doses([(0,128),(0,512),(3,128),(8,128)],544*1024)
            local+=doses([(8,128)],16576,64)+doses([(8,128)],17408,64)
            probe=probe.replace('264*M','544*M').replace('266*M','546*M')
    elif case=='local':
        local=doses(modes)
        for k in (16384,16576,16960,17408):
            local+=doses([modes[i] for i in [0,4,5]],k,64)
    elif case in ('nfs','back'):
        nfs=doses(modes if case=='nfs' else modes[::-1])
    elif case in ('one','less','release'):
        plan='less' if case=='less' else 'cache'
        script=once(script,'nfs=[dose(3),dose(3)]','nfs=[dose(5),dose(6)]')
        script=once(script,"if i and plan in ('cache','less'):","if "+str(case=='release')+":")
    elif case in ('confirm','opposite'):
        pairs=[(0,128),(6,128),(7,128),(0,128)]
        nfs=doses(pairs if case=='confirm' else pairs[::-1])
        if case=='confirm':
            local=doses([(0,128),(0,512),(3,128),(4,128),(5,128),(6,128),(7,128)])
            for k in (16384,16576,17408):
                local+=doses([(0,128),(5,128),(6,128),(7,128)],k,64)
    elif case in ('near','far'):
        pairs=[(0,128),(6,128),(7,128)]
        nfs=doses(pairs if case=='near' else pairs[::-1])
    elif case=='hot':
        probe=probe.replace('264*M','544*M').replace('266*M','546*M')
        probe=once(probe,'static void scan(', (HERE/'hot.inc').read_text()+'\nstatic void scan(')
        probe=once(probe,'fd=open(PATH,O_CREAT','heat(1); fd=open(PATH,O_CREAT')
        probe=once(probe,'unsigned long long begin=us();','heat(0); hot(0); unsigned long long begin=us();')
        probe=once(probe,'p+=request;', 'p+=request; if(!(p%(64*M)) || p==total) hot(p/1024);')
        local=doses(modes+[(7,128)],544*1024)
    elif case=='auto':
        probe=once(probe,'int main(', (HERE/'automatic.inc').read_text()+'\nint main(')
        probe=once(probe,'    OK(argc==6);','    OK(argc==6); automatic(); return 0;')
        probe=once(probe,'    if(!strcmp(argv[1],"seed")){','''    if(!strcmp(argv[1],"seed")){
        for(unsigned j=0;j<2;j++){''')
        probe=once(probe,'fd=open(PATH,O_CREAT','fd=open(j?"/tmp/data/second":PATH,O_CREAT')
        probe=once(probe,'BEGIN+266*M','BEGIN+36*M')
        probe=once(probe,'        return 0;\n    }\n    OK(argc==6);','        }\n        return 0;\n    }\n    OK(argc==6);')
        # Sample just after a multiple of the native asynchronous threshold.
        local=doses([(0,128)],1)
    elif case in ('edges','cuts'):
        probe=probe[:probe.index('static void edges(')]+(HERE/'edges.inc').read_text()+probe[probe.index('int main('):]
        if case=='cuts':
            probe=probe.replace('cmd(7,fd)','cmd(8,fd)').replace('state(7,','state(8,').replace(' && status[13]','')
        local=doses([(8 if case=='cuts' else 7,128)],0)
    elif case in ('dual','dual8'):
        plan='dual'
        script=once(script,'local=[dose(4,128,1)]','local=[dose(7,128,1)]')
    elif case in ('stress','stress7','stress8'):
        plan='severe'
    else:
        raise ValueError(case)
    if plan=='long':
        script=once(script, 'local=[dose(i) for i in [3,4]]', 'local='+repr(local))
        script=once(script, 'nfs=[dose(i) for i in [4,3]]', 'nfs='+repr(nfs))
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        tmp=Path(tmp)
        mode=7 if case in ('edges','dual','stress7') else 6
        if case in ('cuts','stress8','dual8'):
            mode=8
        if case=='dual8':
            script=once(script,'local=[dose(7,128,1)]','local=[dose(8,128,1)]')
        if case in ('confirm','qualify'):
            controller=once((OLD/'hold.c').read_text(),'"0134"','"0134567"')
            if case=='qualify':
                controller=once(controller,'0134567','01348')
            (tmp/'hold.c').write_text(controller)
            steps=once((OLD/'keeper.sh').read_text(),'0 1 3 4','0 1 3 4 5 6 7')
            if case=='qualify':
                steps=once(steps,'0 1 3 4 5 6 7','0 1 3 4 8')
            (tmp/'keeper.sh').write_text(steps.replace('/mnt/hold 3','/mnt/hold '+('8' if case=='qualify' else '7')))
            script=script.replace("if plan=='keeper':","if plan in ('keeper','long'):").replace("elif plan in ('keeper','long'):","elif plan=='keeper':")
        if plan=='dual':
            dual=(OLD/'dual.inc').read_text().replace('cmd(4,fd)','cmd(7,fd)').replace('state(4,','state(7,')
            dual=once(dual,'OK(status[13]>b && status[3]<=g+2);','if(writing) OK(status[13]>b && status[3]<=g+2);')
            dual=once(dual,'if(!writing) OK(status[7]);','if(!writing) OK(status[3]>g+40 && !status[7]);')
            dual=dual.replace('OK(status[6] && status[3]==g);','OK(!status[6] && status[3]==g);',1)
            dual=dual.replace('OK(status[6] && status[3]==g);','OK(!status[6] && status[3]>g);')
            if mode==8:
                dual=dual.replace('cmd(7,fd)','cmd(8,fd)').replace('state(7,','state(8,')
                dual=dual.replace('unsigned g=status[3], b=status[13];','unsigned g=status[3];').replace('status[13]>b && ','')
            (tmp/'dual.inc').write_text(dual)
        for name in ('stress.inc','stress.sh','cache.inc'):
            part=(OLD/name).read_text().replace('cmd(4,fd)',f'cmd({mode},fd)').replace('local 4 ',f'local {mode} ')
            if mode==8:
                part=part.replace('status[14] && !status[3]','!status[3]').replace('veto=%u','grants=%u').replace(',status[12]',',g')
            (tmp/name).write_text(part)
        (tmp/'probe.c').write_text(probe.replace('state(4,end*1024)',f'state({mode},end*1024)'))
        (tmp/'run.sh').write_text(runner)
        ns={'__file__':str(tmp/'guest.py'),'__name__':'fixture'}
        exec(compile(script,'READ-03/guest.py','exec'),ns)
        ns['stage'](kernel,dest,plan)

if __name__=='__main__':
    os.umask(0o077)
    run(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), sys.argv[3])
