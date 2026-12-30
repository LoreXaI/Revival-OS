"""Generate a separate three-boot variant of the sealed g11 recipe."""
from pathlib import Path
import sys
import hashlib

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'virtio'))
from recipe import generate, sub


def derive(dest):
    generate(dest,0,'rw',True)
    p=dest/'retry.py'
    q=dest/'retry.sh'
    if hashlib.sha256(q.read_bytes()).hexdigest() != '58126ecf9b1417cd6105dde7dfa80562bb6ff14e6c36da998585a53f701ad949':
        raise ValueError('g11')
    data=q.read_text()
    read=data[data.index('readback() {'):data.index('sleep 0.3')]
    state=(HERE/'state.sh').read_text()
    one=state+data[:data.index('mdadm --manage "$dev" --fail /dev/sdd3')]
    one=sub(one,'echo RETRY-BEGIN', 'state baseline\necho RETRY-BEGIN')
    one=sub(one,'echo RECOVER-READ', 'state recovering\necho RECOVER-READ')
    one=sub(one,'echo BAD-RANGE-OK', '''echo BAD-RANGE-OK
state latent
dmesg |grep RRPROBE
mdadm --stop "$dev"
examine latent sdd
mdadm --assemble --readonly --run "$dev" /dev/sdc3 /dev/sdd3
state reassembled
readback
mdadm --stop "$dev"
echo RESTART 1
exit 0''')
    q.write_text(one)
    two=state+read+(HERE/'reboot.sh').read_text()+'''
if test "$replacement" = sdd; then
'''+data[data.index('mdadm --manage "$dev" --fail /dev/sdd3'):data.index('for letter in "$peer" sde;')]+'''
state restored
mdadm --stop "$dev"
examine restored sde
echo RESTART 2
exit 0
fi
'''+data[data.index('echo 0 > "$sel"'):]+'''
state verified
'''
    two=sub(two,'echo REPLACEMENT\n','state second-recovery\necho REPLACEMENT\n')
    (dest/'reboot.sh').write_text(two)
    code=sub(p.read_text(),'    return l.exact(cmd,opts,**kw)','    return restart(cmd,opts,kw)\n\n'+(HERE/'restart.py').read_text())
    code=sub(code,'len(sys.argv)==6','len(sys.argv)==7')
    code=sub(code,"    (kit/'fault.sh').write_bytes",'''    (kit/'reboot.sh').write_bytes((here/'reboot.sh').read_bytes())
    original=g.read_text()
    prefix=original[:original.index('if test "$level" = single; then dev=')]
    suffix=original[original.index('mkfs.ext4 '):]
    g.write_text(prefix+'if grep -qw residual.boot=1 /proc/cmdline; then\\n'+original[len(prefix):original.index('mkfs.ext4 ')]+'exit 91\\nelse\\n. /mnt/reboot.sh\\nfi\\n'+suffix)
    (kit/'fault.sh').write_bytes''')
    code=sub(code,"['REDIRECT-OK','DEGRADED-OK','RECOVER-READ','RR-RETURN']", "['STATE verified','RR-RETURN']")
    p.write_text(code)


if __name__=='__main__':
    derive(Path(sys.argv[1]))
