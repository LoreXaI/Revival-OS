"""Client U. All sizes in bytes. No network payloads or client diagnostics retained."""
import argparse
import hashlib
import json
import os
import signal
import stat
import re
import subprocess
import tempfile
import threading
import time
from pathlib import Path

POLL = 0.1
MIB = 1024**2
ZERO = bytes(MIB)


def command(client, host, share, auth, operation):
    return [str(client), '-s', '/dev/null', f'//{host}/{share}', '-A', str(auth),
            '--use-kerberos=off', '--client-protection=encrypt',
            '--option=client min protocol=SMB3_11', '-c', operation]


def exit_status(rc, diagnostics):
    if rc == 0:
        return 'exit_ok'
    if re.search(rb'\b(?:nt_status_[a-z_]*timeout|timed? out|timeout)\b', diagnostics.lower()):
        return 'protocol_timeout'
    return 'client_error'


def digest(path, expected_size, full_sha256=None):
    received = hashlib.sha256()
    expected = hashlib.sha256()
    size = 0
    with path.open('rb') as data:
        for block in iter(lambda: data.read(MIB), b''):
            size += len(block)
            received.update(block)
            if full_sha256 is None:
                expected.update(ZERO[:len(block)])
    if size > expected_size:
        match = False
    elif not size or (full_sha256 and size != expected_size):
        match = None
    elif full_sha256:
        match = received.hexdigest() == full_sha256
    else:
        match = received.digest() == expected.digest()
    return dict(local_bytes=size, sha256=received.hexdigest(), digest_match=match)


def metrics(points, duration, remaining):
    """Only real increments within this process lifetime. No synthetic endpoints."""
    first = points[0][0] if points else None
    gaps = [b[0] - a[0] for a, b in zip(points, points[1:])]
    delivered = points[-1][1] if points else 0
    counts = {str(s): sum(round(g, 6) > s for g in gaps) for s in (2, 5, 10)}
    return dict(delivered_bytes=delivered, duration_s=duration,
                mib_s=delivered/MIB/duration if duration else None,
                first_progress_s=first, max_between_progress_s=max(gaps, default=None),
                terminal_s=max(0, duration-(points[-1][0] if points else 0)),
                post_exit_s=remaining, pauses_over_s=counts,
                per_active_minute={s: n*60/duration if duration else None for s, n in counts.items()})


def observe(argv, target, deadline, cancel, stop_client):
    """A bench deadline never overrides the SMB request timeout."""
    target = Path(target)
    progress = []
    attempt = dict(progress=progress, status='launch_error', rc=None)
    with tempfile.TemporaryFile(dir=target.parent) as diagnostics:
        start = time.monotonic()
        try:
            client = subprocess.Popen(argv, stdout=diagnostics, stderr=subprocess.STDOUT,
                                      stdin=subprocess.DEVNULL)
        except OSError:
            attempt.update(metrics([], time.monotonic()-start, None))
            return attempt
        try:
            last = 0
            next_tick = start
            while True:
                rc = client.poll()
                try:
                    size = target.stat().st_size
                except FileNotFoundError:
                    size = 0
                now = time.monotonic()
                if now <= deadline and size > last:
                    progress.append([round(now-start, 6), size])
                    last = size
                if cancel.is_set():
                    attempt.update(status='interrupted')
                    break
                if rc is not None:
                    diagnostics.seek(0)
                    attempt.update(status=exit_status(rc, diagnostics.read(262144)), rc=rc)
                    break
                if now >= deadline:
                    attempt.update(status='bench_cutoff')
                    break
                next_tick += POLL
                if next_tick < now:
                    next_tick = now + POLL
                cancel.wait(max(0, min(deadline, next_tick)-now))
        finally:
            stop_client(client)
        end = min(now, deadline)
        attempt.update(metrics(progress, max(0, end-start), max(0, deadline-now) if rc is not None else None))
        attempt['observed_after_deadline_s'] = max(0, now-deadline)
        attempt['stop_latency_s'] = time.monotonic()-end
        if attempt['status'] == 'exit_ok' and now > deadline:
            attempt['status'] = 'bench_cutoff'
        return attempt


def check(attempt, target, expected_size, full_sha256=None):
    target = Path(target)
    fields = digest(target, expected_size, full_sha256) if target.is_file() else dict(
        local_bytes=0, sha256=None, digest_match=None)
    attempt.update(fields)
    if attempt['local_bytes'] == 0:
        attempt['digest_match'] = None
    if attempt['digest_match'] is False or attempt['local_bytes'] < attempt['delivered_bytes']:
        attempt['transport_status'] = attempt['status']
        attempt['status'] = 'integrity_error'
    elif attempt['status'] == 'exit_ok':
        attempt['status'] = ('complete' if attempt['delivered_bytes'] == expected_size
                             and attempt['digest_match'] else 'short_file')


def stop_client(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=3)


def validate(url, fixture, auth, size, seconds, sha256):
    match = re.fullmatch(r'//([a-zA-Z0-9._-]+)/([a-zA-Z0-9_-]+)', url)
    if not match or not re.fullmatch(r'[a-zA-Z0-9_-][a-zA-Z0-9_.-]*', fixture):
        raise ValueError('invalid synthetic scope')
    mode = auth.lstat()
    if not stat.S_ISREG(mode.st_mode) or stat.S_IMODE(mode.st_mode) != 0o600 or mode.st_uid != os.getuid():
        raise ValueError('owner-only authentication file required')
    if size <= 0 or seconds <= 0 or (sha256 is not None and not re.fullmatch('[a-f0-9]{64}', sha256)):
        raise ValueError('invalid size, duration or digest')
    return match.groups()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--client', default='smbclient')
    parser.add_argument('--share', required=True, help='//host/share')
    parser.add_argument('--auth', type=Path, required=True, help='Regular file owned by the operator, mode 0600')
    parser.add_argument('--fixture', default='smb-data', help='Synthetic leaf within the share')
    parser.add_argument('--bytes', type=int, required=True, help='Expected size of the complete file')
    parser.add_argument('--seconds', type=int, default=65, help='Bench deadline only')
    content = parser.add_mutually_exclusive_group(required=True)
    content.add_argument('--zero', action='store_true', help='Known zero fixture, also verify partial downloads')
    content.add_argument('--sha256', help='Complete file SHA-256, partial copies remain unverified')
    args = parser.parse_args()
    os.umask(0o077)
    cancel = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: cancel.set())
    try:
        host, share = validate(args.share, args.fixture, args.auth, args.bytes, args.seconds, args.sha256)
    except (ValueError, OSError):
        parser.error('Invalid scope, authentication file, expected size, deadline or digest')
    with tempfile.TemporaryDirectory(prefix='smb-read-') as tmp:
        target = Path(tmp)/'download'
        if not re.fullmatch(r'/[a-zA-Z0-9_./-]+', str(target)):
            parser.error('Use a local TMPDIR without spaces or shell characters')
        argv = command(args.client, host, share, args.auth, f'get {args.fixture} {target}')
        result = observe(argv, target, time.monotonic()+args.seconds, cancel, stop_client)
        result.update(series='U', client='smbclient', direction='download', poll_s=POLL,
                      window_mib_s=result['delivered_bytes']/MIB/args.seconds,
                      expected_bytes=args.bytes, bench_limit_s=args.seconds)
        check(result, target, args.bytes, args.sha256)
        print(json.dumps(result, separators=(',', ':'), allow_nan=False))
        return 0 if result['status'] == 'complete' else 1


if __name__ == '__main__':
    raise SystemExit(main())
