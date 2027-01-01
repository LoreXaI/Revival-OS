"""One disposable ARM926 guest, no external NIC. Reuse 03 and 03B cases."""
from pathlib import Path
import runpy
import tempfile
import os
import sys
HERE=Path(__file__).resolve().parent
B=HERE.parent/'raid1-read-03b'
base=runpy.run_path(str(B/'guest.py'))
once,old=base['once'],base['OLD']

def run(kernel, dest, suite):
    script=(old/'guest.py').read_text()
    runner=(old/'run.sh').read_text()
    runner=runner.replace("    grep '^cpu ' /proc/stat","    "+base['VM']+"\n    grep '^cpu ' /proc/stat")
    probe=(old/'probe.c').read_text()
    probe=once(probe,'    puts("");','''    puts("");
    if (mode && kib) {
        unsigned counts[22];
        OK(read(ctl,counts,sizeof(counts))==sizeof(counts));
        printf("RC %u",kib);
        for(unsigned j=0;j<22;j++) printf(" %u",counts[j]);
        puts("");
    }''')
    local,nfs=[],[]
    plan='long'
    if suite in ('stock','guard','lean'):
        plan='severe'
        mode={'stock':8,'guard':9,'lean':10}[suite]
        probe=once(probe,'state(4,end*1024)',f'state({mode},end*1024)')
    def doses(modes,k=270336,bs=128):
        return [f'{m} 128 {k} {bs}' for m in modes]
    if suite=='fault':
        local=doses([11,12,13,14,9],45056)
        # Sparse page-cache hits across the first possible markers.
        probe=once(probe,'    if (mode) OK(cmd(mode,fd)==8);','''    if (mode==9) {
        int f2=open(PATH,O_RDONLY);
        OK(f2>=0 && !posix_fadvise(f2,0,0,POSIX_FADV_RANDOM));
        for(unsigned j=4160;j<4800;j+=8) chunk(f2,BEGIN+j*4096,4096);
        OK(!close(f2));
    }
    if (mode) OK(cmd(mode,fd)==8);''')
    elif suite in ('cross','reverse'):
        seq=[8,9,10,8,10,9,8] if suite=='cross' else [8,10,9,8,9,10,8]
        nfs=doses(seq)
        if suite=='cross':
            local=doses([8,9,10,8],544*1024)
            local+=doses([8,9,10],17408,64)
            probe=probe.replace('264*M','544*M').replace('266*M','546*M')
    elif suite=='resident':
        local=doses([9],45056)
        probe=once(probe,'    if (mode) OK(cmd(mode,fd)==8);','''    int f2=open(PATH,O_RDONLY);
    OK(f2>=0 && !posix_fadvise(f2,0,0,POSIX_FADV_RANDOM));
    chunk(f2,BEGIN+4372*4096,4096);
    chunk(f2,BEGIN+4416*4096,4096);
    OK(!close(f2));
    if (mode) OK(cmd(mode,fd)==8);''')
    elif plan!='severe':
        raise ValueError(suite)
    script=once(script, 'local=[dose(i) for i in [3,4]]', 'local='+repr(local))
    script=once(script, 'nfs=[dose(i) for i in [4,3]]', 'nfs='+repr(nfs))
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        tmp=Path(tmp)
        (tmp/'probe.c').write_text(probe)
        (tmp/'run.sh').write_text(runner)
        if plan=='severe':
            for name in ('stress.inc','stress.sh'):
                part=(old/name).read_text().replace('cmd(4,fd)',f'cmd({mode},fd)').replace('local 4 ',f'local {mode} ')
                part=part.replace('status[14] && !status[3]','!status[3]').replace('veto=%u','grants=%u').replace(',status[12]',',g')
                (tmp/name).write_text(part)
        ns={'__file__':str(tmp/'guest.py'),'__name__':'fixture'}
        exec(compile(script,'READ-03/guest.py','exec'),ns)
        ns['stage'](kernel,dest,plan)

if __name__=='__main__':
    os.umask(0o077)
    run(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), sys.argv[3])
