#!/usr/bin/env python3
"""Replay ash readers and real shell consumer bodies against controlled local files."""
import os
from pathlib import Path
import subprocess as sp
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
FS = HERE.parent
APPS = FS.parent.parent / 'apps'
SH = '/usr/lib/revival/storage-protection.sh'


def function(path, name):
    """Select a complete top-level function, never the privileged command entry."""
    src = path.read_text()
    start = src.index('\n'+name+'() {') + 1
    end = src.index('\n}\n', start)+3
    return src[start:end].replace(SH, './reader').replace('/proc/net/tcp', './empty')


def exercise(d):
    gate, proof = d/'gate', d/'gate-proof'
    reader = ((HERE/'storage-protection.sh').read_text()
              .replace('/run/revival-storage-protection', '.')
              .replace('/proc/uptime', './now')
              .replace('0:0:1:644', f'{os.geteuid()}:{os.getegid()}:1:644'))
    (d/'reader').write_text(reader)
    (d/'now').write_text('100.00 0.00\n')

    def publish(rev=1, stamp=100, bits='00000', last=None, prefix=''):
        g, p = d/(prefix+'gate'), d/(prefix+'gate-proof')
        g.write_text(f"v1 {stamp} {' '.join(bits)}\n")
        g.chmod(0o644)
        if last is None:
            last = [str(rev) if bit=='1' else '0' for bit in bits]
        p.write_text(f"v1 {rev} {g.stat().st_ino} {stamp} {' '.join(bits)} {' '.join(last)}\n")
        p.chmod(0o644)

    def sh(body, result=0, prefix='. ./reader\n'):
        r = sp.run(['busybox','sh','-euc',prefix+body],cwd=d,
                   stdin=sp.DEVNULL, capture_output=True, timeout=4)
        assert r.returncode == result, (body, r.returncode, r.stdout, r.stderr)

    admit = 'storage_guard && [ "$protect_fresh:$protect_p2p" = 1:0 ]'
    deny = 'if storage_guard; then exit 90; fi; [ "$protect_fresh:$protect_shutdown:$protect_token" = 0:0: ]'
    sh(deny)
    publish()
    sh(admit)
    sh('exec 3<./now 4<./now; storage_guard; [ /proc/self/fd/3 -ef now ] && [ /proc/self/fd/4 -ef now ]')
    publish(9223372036854775807)
    sh(admit)
    for rev in ('0','01','-1','9223372036854775808'):
        publish(rev)
        sh(deny)
    for stamp in ('01',101):
        publish(stamp=stamp)
        sh(deny)
    publish(stamp=70,bits='00001')
    sh('storage_guard; [ "$protect_shutdown" = 1 ]')
    publish(stamp=69,bits='00001')
    sh('storage_guard; [ "$protect_shutdown" = 0 ]')
    (d/'now').write_text('430.00 0.00\n')
    publish()
    sh(admit)
    (d/'now').write_text('431.00 0.00\n')
    sh(deny)
    publish(bits='10000')
    sh('storage_guard; [ "$protect_p2p:$protect_fresh:$protect_token" = 1:0: ]')
    (d/'now').write_text('100.00 0.00\n')
    for f in (gate,proof):
        for suffix in (b'\n', b'\x00', b'B\n'):
            publish()
            f.write_bytes(f.read_bytes()+suffix)
            sh(deny)
        publish()
        f.chmod(0o600)
        sh(deny)
        publish()
        os.link(f,d/'linked')
        sh(deny)
        (d/'linked').unlink()
        f.rename(d/'tmp')
        f.symlink_to(d/'tmp')
        sh(deny)
        f.unlink()
        (d/'tmp').unlink()
        sh(deny)
    for n in range(5):
        history = ['0']*5
        history[n]='1'
        publish(last=history)
        sh(deny)
        publish(bits='0'*n+'1'+'0'*(4-n), last=['0']*5)
        sh(deny)
    # Enter the actual reader. At the single lookup of the clock mutate the
    # paths after both files are bound. Old descriptors stay open throughout.
    cut = "IFS=' ' read -r uptime"
    assert reader.count(cut) == 1
    move = 'mv next-gate gate; mv next-gate-proof gate-proof'
    for mutation in ('mv next-gate gate','mv next-gate-proof gate-proof',move,
                     'touch pending','touch overflow','ln -s absent pending'):
        publish()
        publish(2,prefix='next-')
        injected = reader.replace(cut, mutation+'; '+cut)
        sh('if storage_guard && [ "$protect_fresh" = 1 ]; then exit 91; fi',prefix=injected+'\n')
        for mark in ('pending','overflow'):
            (d/mark).unlink(missing_ok=True)
    # An intermediate pause leaves both final decisions and timestamp equal.
    publish()
    publish(2,bits='11100',prefix='mid-')
    publish(3,last=list('22200'),prefix='next-')
    sh('storage_guard; first=$protect_token; '
       'mv mid-gate gate; mv mid-gate-proof gate-proof; '+move+
       '; storage_guard; [ "$protect_fresh:$protect_p2p" = 1:0 ]; ! storage_guard_same "$first"')
    print('PASS ash descriptors, gate/proof format, bounds, stale, five history bits, swaps, holds and ABA')

    def script(name, body):
        (d/name).write_text('#!/bin/sh\nset -eu\n'+body+'\n')
        (d/name).chmod(0o700)

    (d/'empty').touch()
    (d/'index-request').touch()
    (d/'volume-id').write_text('mock\n')
    (d/'.version').write_text('1\n')
    (d/'autostart').touch()
    script('media-storage','echo ok')
    switches = '''
swap() { if [ "$change" = 1 ]; then mv next-gate gate; mv next-gate-proof gate-proof; fi; }
fail() { exit 44; }
id() { echo 0; }
nohup() { touch launched; }
proc_start() { echo 1; }
'''
    media = function(APPS/'media/revival-media','index_work') + '''
run=. maintenance=. helper=. library_root=mock port=1 pid=1 started=1 state=.
running() { :; }
policy_regular() { :; }
policy_uint() { :; }
df() { printf 'header\\n1 2 3 999999\\n'; }
marker() { echo "$2" > deferred; }
kill() { touch launched; }
watch_scan() { :; }
index_work
wait
'''
    amule = function(APPS/'amule/revival-amule','start').replace('/usr/sbin/revival-apps materialize amule','swap') + '''
enabled=true power_lock=power.lock runtime=. amule_payload=.
validated_settings() { :; }
core_alive() { return 1; }
owned_worker() { return 1; }
jail_mounted() { return 1; }
active_version() { echo 1; }
raid_ready() { :; }
ready() { :; }
start
wait
'''
    # The boot-only deferral is a subshell. Ordinary start must never arm it.
    rt = (FS/'revival-rtorrent').read_text()
    start = rt.index('\ndefer_init() (') + 1
    defer = rt[start:rt.index('\n)\n', start)+3]
    torrent = defer + (function(FS/'revival-rtorrent','manage')
               .replace('/usr/lib/revival/service-recovery.sh','./absent')
               .replace('/var/lib/revival-state/storage-layout-hold','./layout-hold')) + '''
unset REVIVAL_RT_INIT
autostart=./autostart runtime=.
make_runtime() { :; }
managed_running() { return 1; }
owned_supervisor() { swap; return 1; }
managed_ready() { :; }
manage start
wait
'''
    scheduler = function(FS/'storage-maintenance/revival-storage-maintenance','maintenance_protected') + '''
admission_hold() { return 1; }
maintenance_token=
if maintenance_protected; then exit 45; fi
maintenance_token=$protect_token
swap
if maintenance_protected; then [ "$reason" = protection_pending ]; else touch launched; fi
'''
    for name, body in [('media',media), ('amule',amule), ('rtorrent',torrent), ('maintenance',scheduler)]:
        for change in (0,1):
            publish()
            publish(2,prefix='next-')
            script('runtime', 'if [ "$1" = identity ]; then echo mock; else '+
                   (move+'; ' if change else '')+'echo 1 idle; fi')
            (d/'launched').unlink(missing_ok=True)
            sh('change='+str(change)+'\n'+switches+body,44 if change and name in ('amule','rtorrent') else 0)
            assert (d/'launched').exists() == (not change), name
        print('PASS', name, 'stable admission and same-decision new revision blocked before dispatch')


if __name__ == '__main__':
    with TemporaryDirectory(prefix='guard-readers-') as tmp:
        exercise(Path(tmp))
