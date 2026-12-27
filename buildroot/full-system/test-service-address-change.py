"""Exercise the actual SMB/NFS recover branches with fake service operations."""
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent


def run():
    common = (ROOT.parents[1]/'recovery/firstboot-qualification/network-common').read_text()
    text = (ROOT/'service-recovery.sh').read_text()
    smb = (ROOT/'revival-smb-read-only').read_text()
    nfs = (ROOT/'revival-nfs-read-only').read_text()
    block = smb.split('\n    recover)\n')
    assert len(block) == 2
    smb = block[1].split('\n        ;;')[0]
    nfs = nfs[nfs.index('if [ "$1" = recover ]; then'):nfs.index('mkdir -p "$nfs_state"')]+'''
start_owned
if [ "$1" = recover ]; then recovery_moved; exit 10; fi
'''
    # Service side effects are disallowed. Substitute only checks and calls outside recover.
    setup="""
set -eu
runtime=$fixture
access=$requested
owned_pid() { [ "$live" = yes ]; }
running_mode() { echo "$actual"; }
threads() { if [ "$live" = yes ]; then echo 2; else echo 0; fi; }
alive() { [ "$live" = yes ]; }
data_ready() { [ "$changed" != storage ]; }
check_policy() { client=$allowed; read -r dev address proto <"$runtime/interface"; }
check_restart() { data_ready && check_policy || fail; }
fail() { exit 1; }
stop_owned() {
    echo stopped
    if [ "$changed" = withdrawn ]; then echo "eth0 169.254.1.3 link-local" >"$runtime/interface"; fi
    [ "$changed" != failed ]
}
start_owned() { echo started; }
"""
    cases = 0
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        (base/'common').write_text(common)
        for proto, script in [('nfs', nfs), ('smb', smb)]:
            part = setup + text + '\n' + script + '\n'
            for path in ('/run/revival-supervision/', '/run/revival-network-edit/',
                         '/var/lib/revival-state/'):
                part = part.replace(path, tmp+'/')
            part = part.replace('/etc/revival/network-common', tmp+'/common')
            (base/'run').write_text(part.replace('/run/interface', tmp+'/interface'))
            for requested in ('read-only', 'read-write'):
                for label in ('ok', 'same', 'empty', 'ipv4ll', 'invalid', 'wrong-port', 'wrong-mode',
                              'expired', 'storage-layout-hold', 'pending', 'maintenance', 'shutdown',
                              'storage', 'withdrawn', 'failed', 'death', 'death-storage',
                              'wrong-intent', 'prior-failure', 'policy'):
                    if proto == 'smb' and label == 'policy':
                        continue
                    check_case(base, proto, requested, label)
                    cases += 1
    assert cases == 78
    print("PASS 78 service recovery cases")


def check_case(base, proto, requested, label):
    actual = requested
    if label == 'wrong-mode':
        actual = 'read-write' if requested == 'read-only' else 'read-only'
    old = '10.1.1.5' if label == 'same' else '10.1.1.4'
    client = '10.1.1.2'
    attempts = {'expired': 3, 'prior-failure': 2}.get(label, 1)
    (base/'owner').write_text(f'{client} {old} {actual}\n')
    (base/'recovery-intent').write_text('managed\n' if label == 'wrong-intent' else requested+'\n')
    (base/'address').write_text(old+'\n')
    interface = {'empty': '', 'ipv4ll': 'eth0 169.254.1.1 dhcp', 'invalid': 'eth0 10.0.999.1 dhcp',
                 'wrong-port': 'eth3 10.1.1.4 static'}.get(label, 'eth0 10.1.1.5 dhcp')
    (base/'interface').write_text(interface+'\n')
    (base/'recovery-attempts').write_text(str(attempts)+'\n')
    hold = label in ('storage-layout-hold', 'pending', 'maintenance', 'shutdown')
    if hold:
        (base/label).touch()
    env = dict(PATH='/usr/bin:/bin', fixture=str(base), actual=actual, requested=requested,
               live='no' if label.startswith('death') else 'yes',
               changed='storage' if label == 'death-storage' else label,
               allowed='10.1.1.8' if label == 'policy' else client)
    p = subprocess.run(['busybox', 'sh', base/'run', 'recover'], capture_output=True,
                       env=env, text=True, timeout=3)
    if hold:
        (base/label).unlink()
    spent = int((base/'recovery-attempts').read_text()) - attempts
    stopped = label in ('ok', 'prior-failure', 'death', 'withdrawn', 'failed')
    stopped |= label == 'death-storage' and proto == 'nfs'
    started = label in ('ok', 'prior-failure', 'death')
    expected = 10 if started else 4 if label == 'expired' else 3
    if label in ('death-storage', 'failed') or (label == 'storage' and proto == 'smb'):
        expected = 1
    assert p.returncode == expected and not p.stderr, (label, proto, p)
    assert p.stdout == 'stopped\n' * stopped + 'started\n' * started, (label, proto, p)
    assert spent == int(label in ('death', 'death-storage', 'withdrawn', 'failed')), (label, proto, spent)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    run()
