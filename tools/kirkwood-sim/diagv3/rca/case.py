"""Adapt only the synthetic guest fixture. All old sources stay read-only."""
from pathlib import Path
import sys
import hashlib


def create(dest, profile, bus, inject):
    if profile not in ("rr-on", "rr-off", "native", "module") or bus not in ("lsi","virtio"):
        raise ValueError("case")
    if inject not in ("fault", "ordinary", "untagged", "deferred"):
        raise ValueError("injection")
    here = Path(__file__).resolve().parent
    dest.mkdir(mode=0o700)
    sh = (here/"retry.sh").read_text()
    if hashlib.sha256(sh.encode()).hexdigest() != "c0ea06b15f1b644d32d91fbb0457cd960cea520438a1d00352b10530eb7dc945":
        raise ValueError("g2")
    run = (here/"retry.py").read_text()
    if profile in ("native","module"):
        sh = ''.join(line for line in sh.splitlines(True) if '"$sel"' not in line)
        run = run.replace('test -r /sys/module/raid1/parameters/read_region_kb',
                          'test ! -e /sys/module/raid1/parameters/read_region_kb')
        if profile == "module":
            run = run.replace("builtin=len(sys.argv)>5","builtin=False").replace("'LDMIA-U'", "'REF'")
            run = run[:run.index("    b.check(sha(images/")] + run[run.index("def install"):]
            run = run[:run.index("    else:\n        raw=")] + run[run.index("    (kit/'fault.sh'"):]
    elif profile == "rr-off":
        sh = sh.replace('echo 4096 > "$sel"', 'echo 0 > "$sel"').replace('grep -qx 4096 "$sel"', 'grep -qx 0 "$sel"')
    if inject == "ordinary":
        sh = sh[:sh.index('dmesg |grep')] + 'if dmesg |grep -F "I/O error, dev"; then exit 81; fi\necho CLEAN-OK\n' + sh[sh.index('mdadm --readwrite'):]
        run = run.replace("REDIRECT-OK", "CLEAN-OK")
    if inject == "untagged":
        sh = sh.replace('echo RETRY-BEGIN', 'for f in /sys/block/sd[bcd]/device/queue_depth; do echo QD "$(cat "$f")"; done\necho RETRY-BEGIN')
    if bus in ("lsi", "virtio"):
        proc = f"""
def transport(cmd,opts,**kw):
    if {bus!r} == 'virtio':
        opts[opts.index('lsi53c895a,id=fixture')] = 'virtio-scsi-pci,id=fixture'
    if {inject!r} == 'deferred':
        i=next(i for i,s in enumerate(opts) if 'file=blkdebug:' in s)
        f=Path(opts[i].split('file=blkdebug:')[1].split(':')[0])
        rule=f.read_text()
        b.check(rule.count('immediately = "on"')==1, 'rule')
        f.write_text(rule.replace('immediately = "on"', 'immediately = "off"'))
    if {inject!r} == 'ordinary':
        i=next(i for i,s in enumerate(opts) if 'file=blkdebug:' in s)
        opts[i]=opts[i].split('file=blkdebug:')[0]+'file='+opts[i].split('blkdebug.conf:')[1]
    if {inject!r} == 'untagged':
        opts[opts.index('-append')+1]+=' sym53c8xx.cmd_per_lun=0'
    import json
    scsi=opts[opts.index('-drive')+3]
    b.check(scsi=='{bus == "virtio" and "virtio-scsi-pci" or "lsi53c895a"},id=fixture', 'adapter')
    options=dict(controller=scsi, kernel=sha(p['kernel']), profile={profile!r},
                 inject={inject!r}, cmdline=opts[opts.index('-append')+1],
                 bus_disks=sum('bus=fixture.0' in s for s in opts), nic=opts[opts.index('-nic')+1])
    if {inject!r} != 'ordinary':
        arg=next(s for s in opts if 'file=blkdebug:' in s)
        rule=Path(arg.split('file=blkdebug:')[1].split(':')[0])
        options['rule']=rule.read_text()
    b.check(options['nic']=='none' and options['bus_disks']==5, 'scope')
    b.write(out/'options.json',options)
    return l.exact(cmd,opts,**kw)

"""
        run = run.replace('b.pexpect=SimpleNamespace(spawn=l.exact',proc+'b.pexpect=SimpleNamespace(spawn=transport')
    (dest/"retry.sh").write_text(sh)
    (dest/"retry.py").write_text(run)
    (dest/"read.c").write_bytes((here/"read.c").read_bytes())


if __name__ == "__main__":
    create(Path(sys.argv[1]), *sys.argv[2:])
