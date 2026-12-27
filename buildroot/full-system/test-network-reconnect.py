#!/usr/bin/env python3
"""Replay ordinary S40 with synthetic sysfs, no access to the host network."""
import os
import runpy
import signal
import subprocess
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

HERE = Path(__file__).resolve().parent
legacy = runpy.run_path(str(HERE / 'test-network-uplink.py'))
Fixture, write, busybox = (legacy[k] for k in ('Fixture', 'write', 'BUSYBOX'))
COMMANDS = r"""
    sleep) exec /usr/bin/sleep "0.$2" ;;
    timeout) [ ! -e "$root/conflict" ] || exit 1 ;;
    zcip)
        export interface=$3 ip=169.254.10.11
        "$root/bin/busybox" sh "$4" config
        exec /usr/bin/sleep 30 ;;
    udhcpc)
        while [ "$#" -gt 0 ]; do
            case "$1" in
                -i) interface=$2; shift ;;
                -s) event=$2; shift ;;
            esac
            shift
        done
        export interface ip="$(cat "$root/lease")" subnet=255.255.255.0
        "$root/bin/busybox" sh "$event" deconfig
        [ -n "$ip" ] || exit 1
        "$root/bin/busybox" sh "$event" bound
        printf '%s\n' "$$" > "$root/client"
        exec /usr/bin/sleep 30 ;;
    ip)
        case "$2:$3" in
           link:set) exit 0 ;;
           -4:address) exit 0 ;;
        esac
        ;;
"""


def until(predicate, seconds=4):
    deadline = time.monotonic() + seconds
    while not predicate():
        assert time.monotonic() < deadline, predicate
        time.sleep(0.02)


def exists(path, value):
    try:
        return path.read_text().strip() == value
    except FileNotFoundError:
        return False


def prepare(root):
    f = Fixture(root)
    timer = root / 'etc/revival/network-carrier'
    write(timer, timer.read_text().replace('read -r -t 2', 'read -r -t 0.2'))
    script = legacy['COMMANDS'].replace('case "$1" in\n    ip)', 'case "$1" in\n' +
        COMMANDS + '\nesac\ncase "$1" in\n    ip)', 1)
    write(root / 'bin/busybox', script, 0o700)
    write(root / 'lease', '192.168.60.10\n')
    for dev in ('eth0', 'eth1'):
        net = root / 'sys/class/net' / dev
        net.mkdir(exist_ok=True)
        write(net / 'carrier', '1\n')
        write(net / 'carrier_changes', '1\n')
    return f


@contextmanager
def owner(f):
    with (f.root / 'out').open('ab') as log:
        proc = subprocess.Popen([busybox, 'sh', f.event, 'supervise'], env=f.env,
                                stdout=log, stderr=log, start_new_session=True)
        try:
            yield proc
            assert proc.poll() is None
            proc.terminate()
            proc.wait(timeout=6)
            assert not f.interface.exists() and not f.resolver.exists()
        except BaseException:
            print((f.root / 'out').read_text()[-1024:])
            print((f.root / 'calls').read_text()[-1024:])
            raise
        finally:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()


def test_link_and_owner(f):
    carrier = f.root / 'sys/class/net/eth0/carrier'
    changes = carrier.with_name('carrier_changes')
    client = f.root / 'client'
    write(carrier, '0\n')
    with owner(f) as proc:
        time.sleep(0.5)
        assert not f.interface.exists() and 'udhcpc' not in f.log()
        inactive = f.log()
        children = Path(f'/proc/{proc.pid}/task/{proc.pid}/children')
        assert not children.read_text().strip()
        time.sleep(0.5)
        assert f.log() == inactive and not children.read_text().strip()
        write(carrier, '1\n')
        until(lambda: f.resolver.exists() and client.exists())
        assert exists(f.interface, 'eth0 192.168.60.10 dhcp')
        stale = client.read_text()
        token = f.root / 'run/revival-network-owner'
        first = token.read_text().strip()
        assert subprocess.run([busybox,'sh',f.event,'supervise'],env=f.env,timeout=2).returncode != 0
        write(carrier, '0\n')
        until(lambda: not f.interface.exists() and not f.resolver.exists() and not (f.root / 'routes').exists())
        assert not (f.root / 'routes').exists()
        for marker in ('revival-network-edit/pending', 'revival-supervision/maintenance',
                       'revival-supervision/shutdown'):
            flag = f.root / 'run' / marker
            flag.parent.mkdir(exist_ok=True)
            flag.touch()
            write(carrier, '1\n')
            time.sleep(0.5)
            assert 'eth1' not in f.log() and f.log().count('udhcpc -f') == 1
            write(carrier, '0\n')
            flag.unlink()
        write(f.root / 'lease', '192.168.60.11\n')
        write(carrier, '1\n')
        until(lambda: client.read_text() != stale and f.resolver.exists())
        delayed = subprocess.run([busybox, 'sh', f.event, 'renew'], env=f.env | {
            'REVIVAL_P1_PORT': 'eth0', 'REVIVAL_P1_EPOCH': '1', 'REVIVAL_P1_OWNER': first})
        assert delayed.returncode == 1
        assert exists(f.interface, 'eth0 192.168.60.11 dhcp')
        old = client.read_text()
        os.kill(int(old), signal.SIGTERM)
        until(lambda: client.read_text() != old and f.resolver.exists())
        old = client.read_text()
        # A complete flap missed by carrier sampling still changes its counter.
        write(changes, '3\n')
        until(lambda: client.read_text() != old and f.resolver.exists())
        assert 'eth1' not in f.log()
        assert len(list(Path(f'/proc/{proc.pid}/fd').iterdir())) < 12
        write(carrier, '0\n')
        until(lambda: not f.interface.exists())
    write(carrier, '1\n')
    time.sleep(0.5)
    assert not f.interface.exists()
    with owner(f):
        until(lambda: f.resolver.exists())


def test_lease_events(f):
    # Simulate udhcpc's synchronous callbacks after ACK. Their timing and
    # actual lease negotiations belong to the guest, not this fixture.
    with owner(f):
        until(lambda: f.resolver.exists() and (f.root / 'client').exists())
        client = (f.root / 'client').read_bytes()
        owner_id = (f.root / 'run/revival-network-owner').read_text().strip()
        environment = dict(REVIVAL_P1_PORT='eth0', REVIVAL_P1_EPOCH='1',
                           REVIVAL_P1_OWNER=owner_id)
        f.call('renew', **environment)
        assert exists(f.interface, 'eth0 192.168.60.10 dhcp')
        f.call('deconfig', **environment)
        assert not f.interface.exists() and not f.resolver.exists()
        assert not (f.root / 'routes').exists()
        f.call('bound', ip='192.168.60.12', **environment)
        assert exists(f.interface, 'eth0 192.168.60.12 dhcp')
        assert client == (f.root / 'client').read_bytes()
        assert f.resolver.exists() and 'eth1' not in f.log()


def test_deferred_assignment(f):
    for marker in ('revival-network-edit/pending', 'revival-supervision/maintenance',
                   'revival-supervision/shutdown'):
        with owner(f):
            token = f.root / 'run/revival-network-owner'
            until(lambda: f.resolver.exists() and token.exists())
            generation = token.read_text().strip()
            env = dict(REVIVAL_P1_PORT='eth0', REVIVAL_P1_EPOCH='1',
                       REVIVAL_P1_OWNER=generation)
            flag = f.root / 'run' / marker
            flag.parent.mkdir(exist_ok=True)
            flag.touch()
            calls = f.log()
            f.call('renew', **env)
            assert calls == f.log() and f.resolver.exists()
            try:
                f.call('bound', ip='192.168.60.29', **env)
            except subprocess.CalledProcessError as e:
                assert e.returncode == 1
            else:
                raise AssertionError('late assignment accepted')
            until(lambda: not f.interface.exists() and not f.resolver.exists())
            assert '192.168.60.29' not in f.log()
            assert not token.exists()
            flag.unlink()
            until(lambda: f.resolver.exists() and token.read_text().strip() != generation)


def test_rescue(f):
    # The diagnostic image ships no network-carrier, no P1 owner and only
    # the LAN hook. Its original terminal failure must remain observable.
    (f.root / 'etc/revival/network-carrier').unlink()
    f.event.write_bytes(f.event.with_name('network-event-lan').read_bytes())
    with subprocess.Popen([busybox, 'sh', f.root / 'sbin/firstboot-network'],
                          env=f.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          start_new_session=True, text=True) as proc:
        try:
            until(lambda: (f.root / 'dropbear-started').exists())
            write(f.root / 'sys/class/net/eth0/carrier', '0\n')
            log, _ = proc.communicate(timeout=4)
            assert proc.returncode == 1 and 'stop link-or-client-lost' in log
            assert not f.interface.exists() and not (f.root / 'run/revival-network-owner').exists()
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGKILL)


def test_link_local(f):
    write(f.root / 'lease', '')
    with owner(f):
        until(lambda: exists(f.interface, 'eth0 169.254.10.11 link-local'))
        assert f.log().count('udhcpc -f') == 2 and 'eth1' not in f.log()
        assert not f.resolver.exists()
        write(f.root / 'lease', '192.168.60.42\n')
        write(f.root / 'sys/class/net/eth0/carrier_changes', '3\n')
        until(lambda: exists(f.interface, 'eth0 192.168.60.42 dhcp') and f.resolver.exists())


def static_fixture(f):
    # Relocate the native boot commands. No process has access to real ip/arping.
    root = f.root
    native = root / 'usr/libexec/revival/network-native'
    s = native.read_text()
    s = s.replace('root=\n', 'root=' + str(root) + '\n')
    for name in ('/run','/var/lib/revival-state','/etc/revival/', '/tmp/resolv.conf',
                 '/etc/dropbear/', '/root/.ssh/', '/usr/libexec/revival/', '/usr/sbin/',
                 '/bin/busybox','/sbin/dropbear'):
        s = s.replace(name, str(root)+name)
    s = s.replace(".." + str(root) + "/run/", "../run/")
    s = s.replace('[ "$(id -u)" = 0 ]', ':').replace('sleep 2','"$bb" sleep 2')
    write(native,s.replace('#!/bin/sh', f'#!{busybox} sh'),0o700)
    write(native.with_name('network-change'), '#!/bin/sh\nexit 0\n', 0o700)
    write(native.with_name('remote-access'), '#!/bin/sh\nexec /usr/bin/sleep 30\n', 0o700)
    policy = f.policy.with_name('network-static')
    write(policy, 'eth0 192.168.60.30 24 192.168.60.1 192.168.60.53 ' + 'c'*32 + ' native\n')
    return policy


def test_authorized_secondary(f):
    policy = static_fixture(f)
    write(policy, policy.read_text().replace('eth0', 'eth1'))
    carrier = f.root / 'sys/class/net/eth1/carrier'
    with owner(f):
        until(lambda: exists(f.interface, 'eth1 192.168.60.30 static'))
        write(carrier, '0\n')
        until(lambda: not f.interface.exists() and not f.resolver.exists())
        assert 'udhcpc' not in f.log()
        write(carrier, '1\n')
        until(lambda: exists(f.interface, 'eth1 192.168.60.30 static'))


def test_static(f):
    policy = static_fixture(f)
    carrier = f.root / 'sys/class/net/eth0/carrier'
    failed = f.root / 'run/revival-network-static-failed'
    write(carrier, '0\n')
    with owner(f):
        time.sleep(0.5)
        assert not failed.exists() and not f.interface.exists()
        write(carrier, '1\n')
        until(lambda: exists(f.interface, 'eth0 192.168.60.30 static'))
        assert (f.root / 'routes').read_text().endswith('metric 4261\n')
        assert exists(f.resolver, 'nameserver 192.168.60.53')
        write(carrier, '0\n')
        until(lambda: not f.interface.exists() and not f.resolver.exists() and not (f.root / 'routes').exists())
        assert not failed.exists() and not (f.root / 'routes').exists()
        # A saved change applies on the next boot. It is not a new running profile.
        write(policy, policy.read_text().replace('.30 ', '.31 '))
        write(carrier, '1\n')
        until(lambda: exists(f.interface, 'eth0 192.168.60.30 static'))
        assert f.log().count('arping -D') == 2 and 'udhcpc' not in f.log()
        (f.root / 'conflict').touch()
        write(carrier.with_name('carrier_changes'), '3\n')
        until(lambda: exists(f.interface, 'eth0 192.168.60.10 dhcp') and f.resolver.exists())
        assert failed.exists() and 'eth1' not in f.log()


if __name__ == '__main__':
    for test in (test_link_and_owner, test_lease_events, test_link_local, test_static, test_rescue,
                 test_deferred_assignment, test_authorized_secondary):
        with tempfile.TemporaryDirectory(prefix='revival-reconnect-') as name:
            test(prepare(Path(name)))
        print('PASS', test.__name__)
