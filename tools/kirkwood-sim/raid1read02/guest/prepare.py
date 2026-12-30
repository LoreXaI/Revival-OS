"""Generate one isolated READ-02 fixture from the READ-01 guest."""
from pathlib import Path
import sys
import subprocess
here=Path(__file__).resolve().parent
prior=here.parents[1]/'raid1read/guest'
out=Path(sys.argv[1]).resolve()
mode=sys.argv[3]
subprocess.run([sys.executable,'-B',prior/'prepare.py',out,'local',sys.argv[2]],check=True)

def sub(s,old,new):
    if s.count(old)!=1:
        raise ValueError(old)
    return s.replace(old,new)

if mode in ('up','down'):
    g=out/'guest.py'
    # Restore the NFS environment around the position-specific seed.
    base=(prior.parents[1]/'opt02/ra.sh').read_text()
    pre=base.split("case '@ORDER@'")[0]
    post='echo "$initial" > "$ra"'+base.split('echo "$initial" > "$ra"')[1]
    profiles=['128:128:0:1','512:128:0:1','1024:128:0:1','128:128:0:512',
              '128:128:0:1024','128:128:0:8192','128:128:4096:8192']
    if mode=='down':
        profiles.reverse()
    script=(prior/'windows.sh').read_text()
    script=script[:script.index("case '@CASE@'")]+'order="'+' '.join(profiles)+'"\n'+script[script.index('for spec in'):]
    script=sub(script,'member=${rest%:*}', 'member=${rest%%:*}')
    script=sub(script,'rk=${rest#*:}', 'rest=${rest#*:}; rk=${rest%:*}; policy=${rest#*:}')
    script=sub(script,'echo 1 > "$watch"', 'echo "$policy" > "$watch"')
    script=sub(script,'echo WINDOW "$workload"',"""echo WINDOW "$workload"
        if test -r "$ctrl/filecache"; then sed 's/^/CACHE /' "$ctrl/filecache"; fi""")
    (out/'ra.sh').write_text(pre+script+post)
    probe=out/'probe.c'
    text=sub(probe.read_text(),'if(memcmp(ref,buf,DOSE)) fail("stream data");',
        '''for (unsigned k=0;k<DOSE/4;k++) {
                uint32_t v=((j*(DOSE/4)+k)*2654435761u)^0x5aa5c39eu;
                memcpy(ref+4*k,&v,4);
            }
            if(memcmp(ref,buf,DOSE)) fail("stream data");''')
    probe.write_text(text)
else:
    from local import install
    install(here,out,mode)
