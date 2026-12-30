"""Layer this generator over voltest to share all fixtures except the knob."""
from pathlib import Path
import subprocess
import sys
here=Path(__file__).resolve().parent
out=Path(sys.argv[1])
subprocess.run([sys.executable,'-B',here/'voltest.py',out,sys.argv[2]],check=True)
p=out/'local.c'
s=p.read_text()
a=s.index('static int change_bdi(')
b=s.index('static int volumes(',a)
s=s[:a]+'''static int change_bdi(const char *mode) {
    unsigned seq[]={10128,11024,30001,11024,20000,11024};
    int eio=!strcmp(mode,"eio");
    reset(seq[0]);
    int fd=open_big();
    for(unsigned k=0;k<6;k++){
        printf("PHASE %u\\n",k);
        reset(eio && (k==2 || k==3) ? 30003 : seq[k]);
        for(unsigned j=0;j<8*M;j+=STEP)
            check_step(fd,k*8*M+j);
        usleep(100000);showwatch();snapshot(fd,(k+1)*8*M);
    }
    require(!close(fd));
    return 0;
}
'''+s[b:]
p.write_text(s)
p=out/'ra.sh'
s=p.read_text().replace('for m in bound low live disabled eio loose trim pause large explicit random noreuse;', '''echo 1024 > "$ra"
test "$(cat "$ra")" = 1024
for m in bound eio trim pause large explicit random noreuse;''').replace('for LAST in 10128 20128;', 'for LAST in 20128;')
s=s.replace('    ./probe /tmp/nfs-read/big stream','    test "$(cat "$ra")" = 1024\n    ./probe /tmp/nfs-read/big stream')
p.write_text(s)
