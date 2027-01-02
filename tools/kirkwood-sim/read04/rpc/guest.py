# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the pinned RC2 guest in a fresh private directory with no external NIC."""
from pathlib import Path
import hashlib
import os
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
RC2 = '67d1d758be6438b27b4cd1c7557769adea70c3e721fdeed8bbe7e27ac8203bfa'


def run(root, dest, kind):
    src = root/'out/lab-results/grow512-191/guest/trial02'
    tools = root/'out/worktrees/raid1-opt-02/tools/raid1-opt-02/guest'
    for f,pin in [(src/'guest.py','d87e51a403bdd727a37ff774ba24a0921b42bbec50c72e4296865e0950a8c4e6'),
                  (src/'services.sh','943aa62475c2069d0f3a2cf44a467b58274f259c9a8eb37dc504efd3263281ee'),
                  (src/'d16/native','0d64f053b60d4ec41c6fe751160059cdb4d45d4c94583e50d93570242f4dd5c8')]:
        assert hashlib.sha256(f.read_bytes()).hexdigest()==pin
    dest.mkdir(mode=0o700)
    shutil.copytree(src/'d16',dest/'d16')
    shutil.copyfile(src/'guest.py', dest/'guest.py')
    shutil.copyfile(HERE/'probe.c',dest/'probe.c')
    s = (src/'services.sh').read_text()
    prefix = s[:s.index('/mnt/probe seed')]
    setup = s[s.index('ifconfig lo'):s.index('/sbin/mount.nfs')]
    setup = setup.replace('sh /usr/lib/revival/manual-init/S30rpcbind start',
        """echo '/tmp/ram 127.0.0.1(ro,sync,secure,root_squash,all_squash,anonuid=65534,anongid=65534,no_subtree_check,fsid=44)' >> /etc/exports
sh /usr/lib/revival/manual-init/S30rpcbind start""")
    end = s[s.index('umount /tmp/nfs-read\nrpc.nfsd 0')+len('umount /tmp/nfs-read\n'):]
    tests = """
set +x
snapshot() {
    grep -E 'events:|bytes:|xprt:|READ:' /proc/self/mountstats
    grep '^io ' /proc/net/rpc/nfsd
    cat /sys/block/md0/stat
}
dose() {
    sync
    echo 3 >/proc/sys/vm/drop_caches
    echo "RUN $store $1 $2 $3"
    snapshot
    /mnt/probe "$1" "/tmp/nfs-read/file$3" "$2" "$3"
    sleep 0.3
    snapshot
    echo DONE
}
for store in data ram; do
    /sbin/mount.nfs "127.0.0.1:/tmp/$store" /tmp/nfs-read -o vers=3,tcp,nolock,ro
    grep ' /tmp/nfs-read ' /proc/mounts |grep 'rsize=262144'
    test "$(cat "$ctrl/threads")" = 2
    for b in /sys/class/bdi/*/read_ahead_kb; do echo "$b $(cat "$b")"; done
    for off in 0 1024; do
        dose pread 128 "$off"
        dose pread 256 "$off"
        dose pread 1024 "$off"
        dose seq 128 "$off"
        if test "$off" = 0; then dose read 1024 0; fi
        dose pread 128 "$off"
    done
    umount /tmp/nfs-read
done
"""
    seed = """
mkdir /tmp/ram
mount -t tmpfs -o size=80m tmpfs /tmp/ram
for store in data ram; do
    chmod 755 "/tmp/$store"
    for off in 0 1024; do
        /mnt/probe seed "/tmp/$store/file$off" 1024 "$off"
        chmod 644 "/tmp/$store/file$off"
    done
done
"""
    if kind in ('depth', 'volume'):
        tests = tests[:tests.index('    for off in')] + """
    key=$(awk '$5=="/tmp/nfs-read" {print $3}' /proc/self/mountinfo)
    client=/sys/class/bdi/$key/read_ahead_kb
    test "$key" != "9:0" && test "$(cat "$client")" = 128
    for limit in 128 256 512 1024 128; do
        echo "$limit" >"$client"
        echo "LIMIT $(cat "$client")"
        test "$(cat "$ra")" = 128
        dose pread 128 1024
        dose pread 256 1024
    done
    umount /tmp/nfs-read
done
"""
        if kind == 'volume':
            tests = tests.replace('128 256 512 1024 128','128 1024 1536 2048 1536 1024 128')
            tests = tests.replace('128 1024\n        dose pread 256 1024','128 0\n        dose pread 256 0')
    if kind == 'long':
        seed = 'export FULL=1\n/mnt/probe seed /tmp/data/file1024 1024 1024\nchmod 644 /tmp/data/file1024\n'
        setup = '\n'.join(x for x in setup.splitlines() if '/tmp/ram ' not in x)+'\n'
        tests = tests[:tests.index('    for off in')].replace('data ram','data')+"""
    dose pread 128 1024
    dose pread 256 1024
    dose seq 128 1024
    dose pread 1024 1024
    dose pread 128 1024
    umount /tmp/nfs-read
done
"""
    script = prefix+seed+setup+tests+end.replace('umount /var/lib','umount /var/lib\numount /tmp/ram')
    if kind == 'long':
        script = script.replace('umount /tmp/ram\n','')
    (dest/'services.sh').write_text(script)
    env = dict(os.environ, R=str(root), G=str(tools), TMPDIR=str(dest))
    subprocess.run([sys.executable,'-B','guest.py','run:d16:up:write'], cwd=dest, env=env, check=True)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('checks required')
    assert sys.argv[3] in ('cross','depth','long','volume')
    run(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), sys.argv[3])
