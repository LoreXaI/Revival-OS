"""Offline regression for 8c18797. Only fixture files, no real NFS commands."""
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess as sp
import tempfile

HERE = Path(__file__).resolve().parent
BASE = '8c18797d74b81813ff5fdf2dbec0e931226179e3'
SOURCE = 'buildroot/full-system/revival-nfs-read-only'
OLD = '0e8988b5dba315aa4ff07189bc49d3ee2b340132f7f3237bf07683da0eeefd44'
NEW = 'e45da8df3435224a8c71fa897307259e832d09de4507aa84868f6532d0180d2b'
PATCH = '12825375281d414bbdb43371aec50dcedb0259c7f0bb0ee0b72ca454750dbe75'

MOCK = r'''
set -eu
runtime=$PWD
mkdir -p nfsd
target=/srv/revival/data
client=192.0.2.2
address=192.0.2.1
uid=65534 gid=65534
access=read-only export_mode=ro
[ "$case_name" != rw ] || { access=read-write; export_mode=rw; }
case "$case_name" in
    incompatible) echo '+3 +4' > nfsd/versions ;;
    *) echo '+3' > nfsd/versions ;;
esac
echo 0 > nfsd/threads
case "$case_name" in
    active) echo 2 > nfsd/threads; echo 65536 > nfsd/max_block_size ;;
    missing) ;;
    refused) ln -s /dev/full nfsd/max_block_size ;;
    zero) echo 0 > nfsd/max_block_size ;;
    *) echo 65536 > nfsd/max_block_size ;;
esac
fail() { echo "$1" >&2; exit 1; }
threads() { cat nfsd/threads; }
pidof() { return 1; }
grep() { return 0; }
cat() {
    if [ "$case_name" = refused ] && [ "$1" = "$PWD/nfsd/max_block_size" ]; then
        return 1
    elif [ "$case_name" = mismatch ] && [ "$1" = "$PWD/nfsd/max_block_size" ]; then
        echo 131072
    else
        command cat "$@"
    fi
}
exportfs() {
    case "$1" in
        -s) if [ -f exported ]; then command cat exported; fi ;;
        -i) echo "$target $client($3)" > exported ;;
        -u) rm -f exported ;;
        *) exit 90 ;;
    esac
}
stop_daemon() { :; }
stop_rpc() { echo 0 > nfsd/threads; }
start_rpc() {
    [ "$*" = "-H $address -V 3 -t -U 2" ] || exit 91
    [ "$(command cat nfsd/max_block_size)" = 262144 ] || exit 92
    printf '%s\n' "$access" >> started
    echo 2 > nfsd/threads
    if [ "$case_name" = later_failure ]; then return 44; fi
}
start_stub() { :; }
wait_rpc() { :; }
recovery_arm() { :; }
exec 9>lock
'''
POST = r'''
test "$(threads)" = 2
test -f owner
test -f exported
stop_owned
test "$(threads)" = 0
test "$(cat nfsd/max_block_size)" = 262144
printf '%s\n' 65536 >nfsd/max_block_size
test "$(cat nfsd/max_block_size)" = 65536
'''


def need(ok, what):
    if not ok:
        raise ValueError(what)


def main():
    before = sp.check_output(['git', 'show', BASE + ':' + SOURCE])
    patch = (HERE / 'N256.patch').read_bytes()
    need(sha256(before).hexdigest() == OLD and sha256(patch).hexdigest() == PATCH, 'source and patch')
    shells = [['/bin/sh']]
    if shutil.which('busybox'):
        shells.append(['busybox', 'ash'])
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp, SOURCE)
        path.parent.mkdir(parents=True)
        path.write_bytes(before)
        sp.run(['patch', '--batch', '-s', '-p1'], input=patch, cwd=temp, check=True)
        data = path.read_bytes()
        need(sha256(data).hexdigest() == NEW, 'patched script')
        text = data.decode()
        stop = text[text.index('owned_export() {'):text.index('stop_daemon() {')]
        stop += text[text.index('stop_owned() {'):text.index('verify_export() {')]
        stop = stop.replace('timeout -k 2 10 /usr/sbin/rpc.nfsd 0', 'stop_rpc')
        start = text[text.index('table=$(exportfs -s)', text.index('mkdir -p "$nfs_state"')):]
        script = (MOCK + stop + start + POST).replace('/proc/fs/nfsd', '$PWD/nfsd')
        script = script.replace('/usr/sbin/rpc.nfsd -H', 'start_rpc -H').replace(
            'start-stop-daemon -S', 'start_stub -S').replace('modprobe nfsd', 'exit 93').replace(
            'mount -t nfsd', 'exit 94')
        cases = dict(ro=0, rw=0, zero=0, active=1, incompatible=1, missing=1,
                     refused=1, mismatch=1, later_failure=44)
        results = {}
        for shell in shells:
            sp.run(shell + ['-n', str(path)], check=True)
            passed = []
            for name, rc in cases.items():
                with tempfile.TemporaryDirectory(dir=temp) as run:
                    p = sp.run(shell + ['-s', 'start'], cwd=run, input=script, text=True,
                               env=dict(case_name=name, PATH='/usr/bin:/bin'), capture_output=True, timeout=5)
                    need(p.returncode == rc, (name, p.returncode, p.stderr))
                    d = Path(run)
                    need(not (d/'owner').exists() and not (d/'exported').exists(), name + ' cleanup')
                    need((d/'started').exists() == (rc in (0, 44)), name + ' start')
                    need((d/'nfsd/threads').read_text().strip() == ('2' if name == 'active' else '0'),
                         name + ' threads')
                    ctl = d/'nfsd/max_block_size'
                    if name == 'missing':
                        need(not ctl.exists(), name)
                    elif name != 'refused':
                        retained = name in ('later_failure', 'mismatch')
                        need(ctl.read_text().strip() == ('262144' if retained else '65536'), name + ' control')
                    passed.append(name)
            results[' '.join(shell)] = passed
        sp.run(['patch', '--batch', '-R', '-s', '-p1'], input=patch, cwd=temp, check=True)
        need(path.read_bytes() == before, 'reverse')
    print(json.dumps(dict(base=BASE, source=SOURCE, original=OLD, patched=NEW, patch=PATCH,
                          reverse=True, synthetic_cases=results), indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
