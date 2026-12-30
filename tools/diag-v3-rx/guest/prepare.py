"""Generate a private no-NIC guest. Inherit controller, QEMU and md0 checks."""
from pathlib import Path
import runpy,sys
here=Path(__file__).resolve().parent
sim,kernel,out=map(Path,sys.argv[1:4])
case=sys.argv[4]
base=sim/'tools/kirkwood-sim/asym01/convergence/nfs'
make=runpy.run_path(str(base/'prepare.py'))
orders={'pair':'0 20 23 23 20 0','short':'20 23','mixed':'23','errors':'23','extra':'23','drain':'23','refill':'20 23','retry':'23'}
make['setup'](out,kernel,'mixed','guest1' if case=='short' else 'guest12345678901234567')
f=out/'services.sh'
s=f.read_text()
a=s.index('rx=/sys/module')
b=s.index('\nrestore_n\n',a)
fixture=(here/'fixture.in').read_text()
if case in ('refill','retry'):
    fixture=fixture.replace('if test -r /proc/rxcopy; then echo 8 >/proc/sys/kernel/printk; fi','echo 8 >/proc/sys/kernel/printk')
if case in ('errors','extra','drain'):
    fixture=fixture[:fixture.index('for spec in')]+(here/(case+'.in')).read_text()
f.write_text(s[:a]+fixture.replace('@ORDER@',orders[case]).replace('@PROFILE@',case)+s[b:])
f=out/'probe.c'
s=f.read_text()
s=s.replace('unsigned char *src=ref+(i%sizeof(ref));','''unsigned char *src=ref+(i%sizeof(ref));
        if(!init && !rd)
            for(unsigned k=0;k<n;k+=4096) src[k]^=(i>>23)+1;''')
if case=='errors':
    s=s.replace('int main(', (base/'../../rxcopy/guest/controls.h').read_text().replace('4095-32','10239-32').replace('(void)close(fd);','printf("CLOSE %d\\n",close(fd));')+'\nint main(')
    s=s.replace('    int p=open', '    if(argc==3 && !strcmp(argv[1],"ctl")) return control(argv[2]);\n    int p=open')
if case=='extra':
    s=s.replace('int main(', (here/'extra.inc').read_text()+'\nint main(')
    s=s.replace('    int p=open', '    if(argc==3 && !strcmp(argv[1],"extra")) return extra(argv[2]);\n    int p=open')
f.write_text(s)
f=out/'guest.py'
s=f.read_text().replace('    manifest={',f'''    subprocess.run([p['cc'],'-O2','-static','-Wall','-Wextra','-Werror','-D_FILE_OFFSET_BITS=64',{str(here.parent/'control.c')!r},'-o',kit/'control'],check=True)
    manifest={{''')
f.write_text(s)
