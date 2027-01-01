"""Private no-NIC guest only. Use RX2R modular inputs and GROW512 cases."""
from hashlib import sha256
from pathlib import Path
import runpy
import sys

HERE = Path(__file__).resolve().parent


def change(text, before, after):
    if text.count(before) != 1:
        raise ValueError(before)
    return text.replace(before, after)


def pinned(source, pin):
    if sha256(source.read_bytes()).hexdigest() != pin:
        raise ValueError(source)
    return source.read_text()


def probe(sim):
    diag = sim / 'diagv3'
    source = pinned(diag/'ra/fixture.c', '0406263368bd23d2e011bc399e8987146ef70acdfdde7cdc43b3d24c4944afb2')
    cases = pinned(diag/'grow512/guest/cases.inc', '19732393925ed5326170a8e8486dfaa413329b2fb748c72aeaddd8bee987f245')
    edge = pinned(diag/'grow512/guest/boundary.inc', '93fd3545762567c24c488142e1501c1fcb6534d553a7a4866c8f93dd0c0bbbfc')
    edge = change(edge, '==cut-limit', '==(ssize_t)(cut-limit)')
    source = change(source, '"/mnt/test"', '"/mnt/guest.sh"')
    source = change(source,'static void state(unsigned mode){','static void state_silent(unsigned mode){')
    source = change(source,'    printf("RA mode=', '}\nstatic void state(unsigned mode){\n    state_silent(mode);\n    printf("RA mode=')
    cases = change(cases,'OK(cmd(1,fd)==8 && cmd(3,fd)==-1 && errno==EBUSY); state(1);',
                   'OK(cmd(1,fd)==-1 && errno==EINVAL); state(0);')
    plus = '''if(!strcmp(argv[1],"plus")){
        OK(cmd(3,fd)==8);
        scan(fd,0,16*M); state(3); OK(!status[3]);
        scan(fd,16*M,192*1024); state(3);
        OK(status[3]==1 && status[4]==4128);
        OK(cmd(0,0)==8); state(0);
    }'''
    return (source[:source.index('if(!strcmp(argv[1],"guard")){')] + cases + ' else ' +
            plus + ' else ' + edge + ' else { OK(0); }\n' +
            source[source.rindex('    OK(!close(ctl) && !close(fd));'):])


def services(sim):
    orig = (sim/'opt02/ra.sh').read_text()
    nfs = orig[orig.index('ifconfig lo'):orig.index("case '@ORDER@'")]
    nfs += '''
rpc.nfsd -H 127.0.0.1 -V 3 -t -U 2
orig=$(cat "$block")
rpc.nfsd 0
echo 262144 > "$block"
rpc.nfsd -H 127.0.0.1 -V 3 -t -U 2
test "$(cat "$ctrl/threads")" = 2
test "$(cat "$block")" = 262144
/sbin/mount.nfs 127.0.0.1:/tmp/data /tmp/nfs-read -o vers=3,tcp,nolock,ro
grep ' /tmp/nfs-read ' /proc/mounts |grep 'rsize=262144'
sync
echo 3 >/proc/sys/vm/drop_caches
cat "$ctrl/filecache" || :
/mnt/probe nfs
cat "$ctrl/filecache" || :
grep 'READ:' /proc/self/mountstats
umount /tmp/nfs-read
rpc.nfsd 0
''' + orig[orig.index('echo "$orig" > "$block"'):]
    return '''grep -qw opt01.synthetic=1 /proc/cmdline
test "$dev" = /dev/md0 && test "$data" = /tmp/data
for m in sunrpc grace lockd nfsd nfs nfsv3; do
    insmod /mnt/$m.ko
    test -d /sys/module/$m
done
umount "$data"
mount -o noatime "$dev" "$data"
ra=/sys/block/md0/queue/read_ahead_kb
old=$(cat "$ra")
echo 128 > "$ra"
test "$(cat "$ra")" = 128
/mnt/probe seed
chmod 644 /tmp/data/big
touch /tmp/out
/mnt/check /tmp/data/big /tmp/out
for case_name in stop16 plus jump return eof; do
    sync
    echo 3 >/proc/sys/vm/drop_caches
    /mnt/probe "$case_name"
done
''' + nfs + '''
for case_name in equal short; do
    sync
    echo 3 >/proc/sys/vm/drop_caches
    /mnt/probe "$case_name"
done
echo "$old" > "$ra"
test "$(cat "$ra")" = "$old"
echo "RA-RESTORED $old"
sync
umount "$data"
mount -o ro,noload "$dev" "$data"
echo PASS-RA-UNIFIED
'''


def prepare(sim, kernel, out):
    pinned(sim/'opt02phy/ram/guest.py','2f8cdd1fe10ccb1b145d27b8c857cf213ed9b64dbc9cc3b88f1712e50099a39b')
    make = runpy.run_path(str(sim/'asym01/convergence/nfs/prepare.py'))
    make['setup'](out,kernel,'mixed','guest12345678901234567')
    (out/'probe.c').write_text(probe(sim))
    (out/'services.sh').write_text(services(sim))
    (out/'check.c').write_bytes((HERE/'check.c').read_bytes())
    launcher = out/'guest.py'
    text = change(launcher.read_text(), 'p=b.inputs(lab,work)', """initial = HERE/'baseline'
k = initial/'build/linux-6.12.119/arch/arm/boot'
k.mkdir(parents=True)
(k/'zImage').write_bytes((lab/'lab-results/raid1-opt-02/c/kit/native').read_bytes())
p=b.inputs(lab,initial)""")
    text = change(text,'    manifest={',"""    subprocess.run([p['cc'],'-O2','-static','-Wall','-Wextra','-Werror','-D_FILE_OFFSET_BITS=64',HERE/'check.c','-o',kit/'check'],check=True)
    manifest={""")
    launcher.write_text(text)


if __name__ == '__main__':
    prepare(*map(Path,sys.argv[1:]))
