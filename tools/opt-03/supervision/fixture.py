# SPDX-License-Identifier: GPL-2.0
"""OPT-03. Reconstruct the healthy BusyBox supervision tree offline."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

TOOLS = Path(__file__).resolve().parents[1]
ROOT = TOOLS.parents[1]
PROFILES = ('ref', 'discovery', 'recover', 'combined')
EXECUTABLES = {
    'smb.recover': 'revival-smb-read-only',
    'nfs.recover': 'revival-nfs-read-only',
    'rtorrent.recover': 'S53revival-rtorrent',
    'observer.recover': 'S55revival-observer',
    'discovery.refresh': 'revival-discovery',
    'sleep 15': 'fake-sleep',
    'supervise': 'test',
    'id -u': 'fake-id',
    'id.web': 'fake-id',
    'hostname': 'fake-hostname',
    'ip': 'fake-ip',
    'readlink.exe': 'fake-readlink',
    'rpcbind.test': 'fake-start-stop-daemon',
    'mountd.test': 'fake-start-stop-daemon',
    'smb_listening': 'discovery-smb-listening',
    'flock -n 8': 'flock',
    'flock -n 9': 'flock',
    'flock 8': 'flock',
    'worker_lock': 'flock',
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def expected(profile):
    """Preregistered parentage and labels. Timeout keeps its PID on exec."""
    require(profile in PROFILES, 'invalid profile')
    recover = profile in ('recover', 'combined')
    discovery = profile in ('discovery', 'combined')
    rows = []

    def node(label, creator=None):
        branch = rows[creator]['branch'] if creator is not None else 'control'
        if label.endswith(('.refresh', '.recover')):
            branch = label.split('.')[0]
        number = len(rows)
        rows.append(dict(id=number, creator=creator, branch=branch, proposed=label))
        return number

    def leaves(parent, *labels):
        for label in labels:
            node(label, parent)

    def timed(label, optimized):
        service = node(label, check)
        node('timeout.watchdog', node('timeout.fork', service))
        node('id -u', service)
        if not optimized:
            node('mkdir -p', service)
        return service

    root = node('supervise')
    check = node('check', root)
    leaves(check, 'flock -n 9', 'raid_health', 'mktemp', 'stat.proof')
    leaves(timed('smb.recover', recover), 'flock -n 9', 'readlink.exe')
    nfs = timed('nfs.recover', recover)
    node('flock -n 9', nfs)
    if not recover:
        node('cat.threads', node('threads', nfs))
    leaves(nfs, 'rpcbind.test', 'mountd.test')
    node('stat.proof_same', check)
    rt = timed('rtorrent.recover', recover)
    leaves(rt, 'ls.runtime', 'awk.runtime', 'flock -n 8', 'stat.proof')
    if not recover:
        node('proc_start', rt)
    leaves(timed('observer.recover', recover), 'flock 8', 'worker_lock')
    refresh = timed('discovery.refresh', discovery)
    node('flock -n 9', refresh)
    if discovery:
        leaves(node('address_hex', refresh), 'ip', 'awk.interface')
        leaves(refresh, 'hostname', 'cat.current')
    else:
        leaves(refresh, 'cat.carrier', 'ip', 'awk.interface', 'hostname', 'printf.host', 'grep.host')
        leaves(node('address_hex', refresh), 'printf.address', 'awk.address')
        node('cat.current', node('current', refresh))
    leaves(refresh, 'smb_listening', 'grep.smb')
    endpoint = node('https_port', refresh)
    if discovery:
        leaves(endpoint, 'stat.endpoint', 'id.web', 'awk.tcp')
    else:
        leaves(endpoint, 'ls.endpoint', 'awk.endpoint', 'id.web', 'printf.hex', 'awk.tcp')
    leaves(refresh, 'grep.https', 'process_pid.avahi')
    leaves(check, 'cmp', 'rm.EXIT')
    node('sleep 15', root)
    return rows


def shape(profile):
    parents = {}
    for row in expected(profile)[1:]:
        parents.setdefault(row['creator'], []).append(row['id'])
    return parents


# Defend the private path substitutions below against silently drifting sources.
BASE = {
    'supervisor': ('buildroot/full-system/revival-supervise',
        '313dfe956fca8536f8ebf1ee65e8ee9730d61bdf25a43e0c443898bc3979d2d9'),
    'discovery': ('buildroot/full-system/discovery/revival-discovery',
        '0e349fddbaea50fd3119bf7439551fc7ed11d5e686db152fe8fac91779399133'),
    'rt': ('buildroot/full-system/revival-rtorrent',
        '5e34650a641dcd55c12c55effddf9d9d5b8b3f2864a8c592eaf56f88e68e80fa'),
    'observer': ('buildroot/package/revival-lan-observer/S55revival-observer',
        'da75f71518f0c398ad467bf6ec573492090137cc804bd7fd1f92058d9d532ef7'),
    'nfs': ('buildroot/full-system/revival-nfs-read-only',
        '96c5cb00e2101dfe59ec28fc6982a9369f974ef4ce395a28fd0fc73f65bc3526'),
    'smb': ('buildroot/full-system/revival-smb-read-only',
        '89b0fd128b0a2cbf700affd051338cfddb42c1b8876996e7ace31bdd66494fe3'),
    'protection': ('buildroot/full-system/storage-protection/storage-protection.sh',
        'acdb211f65a36b410a2f2555e8574278dce95289273e2d1c18284ae42796aa91'),
    'service': ('buildroot/full-system/service-recovery.sh',
        '39efbaa45cd515b0faa843a67476596dada946509a2945986e64d1f5bf3c552c'),
    'common': ('recovery/firstboot-qualification/network-common',
        '673f50e31a4e7394eff84d77b6ee37519d07f6a9bfa16f8955c6b00ca8eee550'),
}
VARIANTS = {
    'observer': ('recover/observer.patch',
        '650817c9ae87fa4114f0bf340386cb546f224830bbdc2b982b5c718a214875f0',
        'c967ac0bc2a2b54dfffd8d6924c9ea7bfaf60929020a3a734d7e97b8a2b98c70'),
    'nfs': ('recover/nfs.patch',
        '1ace8228137a1a054c0e185120a65b9bd8c50ba99bef2de1ec7e44b0bd0ce24c',
        'abb81cbc4d101825469c0938290c7fb66a5fabe1c26a456c4081a39271773ca5'),
    'rt': ('recover/rt.patch',
        '8272f84e385ad291a444d8ce17e3e92b52f549dfa50ccd819f7ffb2017209517',
        '68146ffae08779447cf74f1d27a5b648265df31a8ae2ac831d437e3682d297ba'),
    'smb': ('recover/smb.patch',
        '2a53d35b62cc4c7118e7f8a5ec638cc22322c6b64ad68cdf7ca18af8c654fa1b',
        'a6d48a3e39393a2e0f34d18a921d830f98dd76a52decad6a7e212184d7ffd0e8'),
    'discovery': ('discovery/revival-discovery.patch',
        '5ca1c54fd72cd2089aa5778f6121fc542f87e14e121818cd7af36bcdf3536d32',
        'a3d0511c2b0bdcbca386c3184f8bf85d0f652f41c05770006640230e51d0f638'),
}


def pinned(path, digest):
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == digest, f'unexpected input {path.name}')
    return data


def sources(profile):
    require(profile in PROFILES, 'invalid profile')
    contents = {}
    with tempfile.TemporaryDirectory() as work:
        for key, (name, digest) in BASE.items():
            src = pinned(ROOT / name, digest)
            variant = 'discovery' if key == 'discovery' else 'recover'
            if key in VARIANTS and profile in (variant, 'combined'):
                diff, sha, result = VARIANTS[key]
                target = Path(work) / key
                target.write_bytes(src)
                subprocess.run(['patch', '--batch', '--forward', '--fuzz=0', '-s', key],
                               input=pinned(TOOLS / diff, sha), cwd=work, check=True)
                src = pinned(target, result)
            contents[key] = src.decode('ascii')
    return contents


def write(path, text, mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(mode)


def extract(text, start, end):
    return text[text.index(start):text.index(end, text.index(start))]


def applets(home):
    box = home / 'bin'
    box.mkdir()
    for name in 'ls mkdir grep cat awk cmp mktemp chmod mv rm timeout stat'.split():
        (box / name).symlink_to('/bin/busybox')
    (box / 'flock').symlink_to(shutil.which('flock'))
    ops = {
        'id': 'case "$*" in "-u") echo 0;; "-u revival-web") echo 105;; *) exit 99;; esac',
        'sleep': '[ "$1" = 15 ] && [ ! -e /proc/$$/fd/8 ] && [ ! -e /proc/$$/fd/9 ]',
        'hostname': 'echo synthetic',
        'readlink': f'echo {home}/usr/sbin/smbd',
        'ip': 'echo "2: eth0 inet 10.1.2.3/24"',
        'start-stop-daemon': 'case " $* " in *" -K -t "*) exit 0;; *) exit 99;; esac',
    }
    for name, script in ops.items():
        write(box / ('fake-' + name), '#!/bin/busybox sh\n' + script + '\n', 0o700)


def render(home, scripts):
    """Populate an empty private directory and hold the synthetic worker lock."""
    require(home.is_absolute() and re.fullmatch(r'/[a-zA-Z0-9._/-]+', str(home))
            and not home.is_symlink() and not any(home.iterdir()), 'unsafe fixture root')
    applets(home)
    uid, gid = os.getuid(), os.getgid()

    def shell(text):
        # BusyBox may run internal applets even if the PATH has substitutes.
        tokens = ['ip -4', 'id -u', 'start-stop-daemon -K', 'readlink "', 'sleep 15', 'logger -t']
        for token in tokens:
            text = text.replace(token, 'fake-' + token)
        text = text.replace('$(hostname)', '$(fake-hostname)')
        text = text.replace('#!/bin/sh', '#!/bin/busybox sh')
        text = text.replace('PATH=/usr/sbin:/usr/bin:/sbin:/bin', 'PATH=' + str(home / 'bin'))
        text = text.replace('$3==0 && $4==0', f'$3=={uid} && $4=={gid}')
        text = text.replace('81a4:1:0:0:', f'81a4:1:{uid}:{gid}:')
        paths = ('/run/', '/etc/revival/', '/usr/lib/revival/', '/var/lib/revival-state/',
                 '/etc/init.d/', '/usr/libexec/revival/', '/sys/', '/usr/sbin/')
        return re.sub('|'.join(map(re.escape, paths)), lambda m: str(home) + m[0], text)

    def wrapper(name, text):
        marker = '[ ! -e /proc/$$/fd/8 ] && [ ! -e /proc/$$/fd/9 ] || exit 98\n'
        text = text.replace('#!/bin/sh\n', '#!/bin/sh\n' + marker, 1)
        require(marker in text, 'wrapper guard')
        write(home / name, shell(text), 0o700)

    main = shell(scripts['supervisor'])
    pause = 'fake-sleep 15 8>&-'
    require(main.count(pause) == 1, 'cadence')
    write(home / 'test', main.replace(pause, pause + '\n            break'), 0o700)
    write(home / 'etc/revival/network-common', scripts['common'])
    write(home / 'usr/lib/revival/service-recovery.sh', shell(scripts['service']))
    guard = scripts['protection'].replace('prefix=0:0:1:644', f'prefix={uid}:{gid}:1:644')
    write(home / 'usr/lib/revival/storage-protection.sh', shell(guard))

    md = home / 'sys/class/block/md0/md'
    for k, v in [('level', 'raid1'), ('sync_action', 'idle'), ('degraded', '0')]:
        write(md / k, v + '\n')
    for k in ('smb', 'nfs-read-only', 'rtorrent', 'observer-service'):
        kind = 'managed' if k in ('rtorrent', 'observer-service') else 'read-only'
        write(home / 'run' / ('revival-' + k) / 'recovery-intent', kind + '\n')
    (home / 'run/revival-rtorrent').chmod(0o711)
    write(home / 'run/interface', 'eth0 10.1.2.3 dhcp\n')
    state = home / 'run/revival-supervision'
    write(state / 'snapshot', 'mode=normal\nraid=healthy\n', 0o644)
    state.chmod(0o755)
    proof = home / 'run/revival-storage-protection'
    now = Path('/proc/uptime').read_text().split('.')[0]
    write(proof / 'gate', f'v1 {now} 0 0 0 0 0\n', 0o644)
    inode = (proof / 'gate').stat().st_ino
    write(proof / 'gate-proof', f'v1 1 {inode} {now} 0 0 0 0 0 0 0 0 0 0\n', 0o644)

    # Keep only paths needed for the healthy result, rejecting actual recovery.
    smb = scripts['smb']
    smb = (smb[:smb.index('policy_enabled()')] + extract(smb, 'owned_pid()', 'running_mode()')
           + extract(smb, '        moving_listener=no', '            [ "$(running_mode)"')
           + '        fi\nexit 99\n')
    wrapper('usr/sbin/revival-smb-read-only', smb)
    write(home / 'run/revival-smb/managed.pid', '321\n')
    write(home / 'run/revival-smb/address', '10.1.2.3\n')

    nf = scripts['nfs']
    nf = (nf[:nf.index('data_ready()')] + extract(nf, 'threads()', 'wait_rpc()')
          + extract(nf, 'if [ "$1" = recover ]; then', '                # Preserve the old')
          + '            fi;; esac\nfi\nexit 99\n')
    wrapper('usr/sbin/revival-nfs-read-only', nf.replace('/proc/fs/nfsd/threads', str(home / 'threads')))
    write(home / 'threads', '4\n')
    write(home / 'run/revival-nfs-read-only/owner', '10.1.2.4 10.1.2.3 read-only\n')

    rt = scripts['rt']
    rt = rt[:rt.index("        runtime_mounted && fail 'managed runtime mounts remain after crash'")]
    rt += '        return 99\n    fi\n    return 99\n}\nmanage "$@"\n'
    rt = rt.replace('"/proc/$1/stat"', '"' + str(home / 'fake-stat') + '"')
    wrapper('etc/init.d/S53revival-rtorrent', rt)
    write(home / 'fake-stat', '321 (worker) S ' + '0 ' * 18 + '88\n')
    write(home / 'run/revival-rtorrent/managed.pid', '321 88 901 87\n')
    write(home / 'var/lib/revival-state/rtorrent-autostart', 'enable\n')

    obs = scripts['observer']
    obs = obs[:obs.index('            recovery_claim managed')] + '            exit 99\n        fi;; esac\nexit 99\n'
    wrapper('etc/init.d/S55revival-observer', obs)
    disc = scripts['discovery']
    disc = disc.replace('/proc/net/tcp', str(home / 'net.tcp'))
    disc = disc.replace('"/proc/$pid/exe"', '"' + str(home / 'proc') + '/$pid/exe"')
    disc = disc.replace('if ! kill -TERM "$pid" && process_pid "$1" "$2" >/dev/null; then return 1; fi', 'exit 99')
    disc = disc.replace('kill -HUP "$pid"', 'exit 99')
    disc = disc.replace('start-stop-daemon -S', 'exit 99 # -S')
    require('kill -' not in disc and 'start-stop-daemon' not in disc, 'discovery side effects')
    wrapper('usr/sbin/revival-discovery', disc)
    write(home / 'sys/class/net/eth0/carrier', '1\n')
    write(home / 'run/revival-observer-service/endpoint', 'eth0 10.1.2.3 eth0 8080 alias\n', 0o644)
    write(home / 'net.tcp', '0: 0302010A:1F90 0 0A 0 0 0 105\n')
    write(home / 'usr/libexec/revival/discovery-smb-listening',
          '#!/bin/busybox sh\n[ "$1" = 0302010A ]\n', 0o700)
    runtime = home / 'run/revival-discovery'
    write(runtime / 'current', 'eth0 10.1.2.3 synthetic\n')
    for index, (tag, name) in enumerate([('wsdd2', 'wsdd2'), ('avahi', 'avahi-daemon')], 11):
        path = home / 'usr/sbin' / name
        write(path, '')
        link = home / 'proc' / str(index) / 'exe'
        link.parent.mkdir(parents=True)
        link.symlink_to(path)
        write(runtime / (tag + '.pid'), str(index) + '\n')
    for name, port in [('smb', 445), ('https', 8080)]:
        write(runtime / 'services' / (name + '.service'),
              f'  <service><type>_{name}._tcp</type><port>{port}</port></service>\n')
    lock = (home / 'run/revival-observer-service/worker.lock').open('w')
    fcntl.flock(lock, fcntl.LOCK_EX)
    return lock


def trace_tree(root):
    """Use fork entry timestamps so a vfork child cannot precede its creator."""
    births = []
    processes = {}
    for file in root.glob('fork.*'):
        pid = int(file.suffix[1:])
        execs = []
        status = None
        for line in file.read_text().splitlines():
            timestamp, _, call = line.partition(' ')
            require('(INJECTED)' not in line, 'unexpected network operation')
            if call.startswith(('fork(', 'clone(', 'clone3(', 'vfork(')):
                child = re.search(r'= ([0-9]+)$', call)
                if child:
                    births.append((int(timestamp.replace('.', '')), pid, int(child[1])))
            if call.startswith('execve(') and call.endswith(' = 0'):
                execs.append(Path(call.split('"')[1]).name)
            if call.startswith('exit_group('):
                status = int(call.partition('(')[2].partition(')')[0])
        processes[pid] = dict(execs=execs, status=status)
    births.sort()
    require(len({t for t, _, _ in births}) == len(births), 'ambiguous fork order')
    children = {c for _, _, c in births}
    require(len(children) == len(births) and children < processes.keys(), 'missing or repeated process')
    first, = processes.keys() - children
    # run checks UID, directory, ls|awk and worker lock once before the loop.
    startup = [processes[c] for _, p, c in births[:5] if p == first]
    require(len(startup) == 5 and all(r['status'] == 0 for r in startup)
            and startup[0]['execs'] == ['fake-id'] and startup[-1]['execs'] == ['flock'],
            'unexpected startup')
    ids = {first: 0}
    rows = [dict(id=0, creator=None, **processes[first])]
    for _, parent, child in births[5:]:
        require(parent in ids and child not in ids, 'incomplete or interleaved ancestry')
        ids[child] = len(ids)
        rows.append(dict(id=ids[child], creator=ids[parent], **processes[child]))
    return rows


def validate(profile, rows):
    targets = expected(profile)
    require(len(rows) == len(targets), 'unexpected number of children')
    result = []
    for row, target in zip(rows, targets, strict=True):
        label = target['proposed']
        require((row['id'], row['creator']) == (target['id'], target['creator']), 'shape ' + label)
        status = 3 if label.endswith('.recover') else int(label == 'worker_lock')
        require(row['status'] == status, 'status ' + label)
        if label in EXECUTABLES:
            require(row['execs'][-1:] == [EXECUTABLES[label]], 'exec ' + label)
        result.append(dict(target, status=status, execs=row['execs']))
    return result


def observed(profile):
    """Run one synthetic cycle. Discard local PIDs, arguments and raw paths."""
    scripts = sources(profile)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        with render(root, scripts):
            snapshot = root / 'run/revival-supervision/snapshot'
            before = snapshot.stat()
            command = [
                'strace', '-qq', '-ff', '-ttt', '-s', '512',
                '-e', 'trace=process,socket,connect', '-e', 'inject=socket,connect:error=EPERM',
                '-o', 'fork', './test', 'run',
            ]
            run = subprocess.run(command, cwd=root, env=dict(PATH=str(root / 'bin')),
                                 capture_output=True, timeout=8, executable=shutil.which('strace'))
            require(not (run.returncode or run.stderr or run.stdout), 'fixture failed')
            require(snapshot.stat().st_ino == before.st_ino
                    and snapshot.read_bytes() == b'mode=normal\nraid=healthy\n'
                    and not list(snapshot.parent.glob('snapshot.*')), 'unexpected snapshot change')
            return validate(profile, trace_tree(root))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', choices=PROFILES)
    parser.add_argument('--expected', action='store_true', help='predict only, do not run the fixture')
    args = parser.parse_args()
    profiles = [args.profile] if args.profile else PROFILES
    action = expected if args.expected else observed
    print(json.dumps({key: action(key) for key in profiles}, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
