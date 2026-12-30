#!/usr/bin/env python3
"""Replay Discovery offline on synthetic root, procfs, network and daemons."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import runpy
import shlex
import shutil
import subprocess as sp
from hashlib import sha256
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[2] / "buildroot/full-system/discovery"
BASE = "0e349fddbaea50fd3119bf7439551fc7ed11d5e686db152fe8fac91779399133"
TRIAL = "a3d0511c2b0bdcbca386c3184f8bf85d0f652f41c05770006640230e51d0f638"
DIFF = "5ca1c54fd72cd2089aa5778f6121fc542f87e14e121818cd7af36bcdf3536d32"
HELPER = "56298fad970cf59262a8f5af89ebe3dd46504f1b7561b9bd7fc0fdd5ea34a4de"
FIXTURE = "b83bb66652f699942731598b1ad35aec05fa10886b4c3d64fa0a5c35a566923c"
ARM_BUSYBOX = "2140553f24b1b34d1e29cba688e003dab85dca619bee1d67102a1e748979a897"


def pinned(path, expected):
    if not path.is_file():
        raise SystemExit(f"Input mancante: {path}")
    data = path.read_bytes()
    if sha256(data).hexdigest() != expected:
        raise SystemExit(f"SHA-256 inatteso: {path}")
    return data


def versions(work):
    # Reconstruct either version from the other, also after possible promotion.
    diff = pinned(HERE / "revival-discovery.patch", DIFF)
    src = SOURCE / "revival-discovery"
    if not src.is_file():
        raise SystemExit(f"Input mancante: {src}")
    original = src.read_bytes()
    start = sha256(original).hexdigest()
    if start not in (BASE, TRIAL):
        raise SystemExit("Launcher diverso sia da N256 sia dal prototipo")
    copy = work / "launcher"
    copy.write_bytes(original)
    for rev in ([True, False] if start == TRIAL else [False, True]):
        sp.run(["patch", "--batch", "--fuzz=0", "-s", "-R" if rev else "-N", copy],
               input=diff, cwd=work, check=True)
        body = pinned(copy, BASE if rev else TRIAL).decode()
        if rev:
            ref = body
        else:
            trial = body
    assert copy.read_bytes() == original
    return ref, trial


def write(path, text, mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(mode)


def adapt(text):
    """Only pinned inputs. No host identities, daemon launches, sockets or signals."""
    text = text.replace("PATH=/usr/sbin:/usr/bin:/sbin:/bin", "PATH=./bin")
    # Explicit paths bypass any BusyBox applet lookup of the host environment.
    for name in ("id", "hostname"):
        text = text.replace("$(" + name, "$(./bin/" + name)
    text = text.replace("ip -4", "./bin/ip -4")
    for prefix in ("/run/", "/usr/sbin/", "/proc/", "/sys/"):
        text = text.replace(prefix, "." + prefix)
    text = text.replace("/usr/libexec/revival/discovery-smb-listening", "./bin/listener")
    text = text.replace("kill -", "fake_kill -").replace("sleep 1", "fake_sleep 1")
    text = text.replace("chown avahi:avahi", "fake_chown avahi:avahi")
    text = text.replace("start-stop-daemon", "fake_start")
    text = text.replace("81a4:1:0:0:", f"81a4:1:{os.getuid()}:{os.getgid()}:")
    text = text.replace("$3==0 && $4==0", f"$3=={os.getuid()} && $4=={os.getgid()}")
    assert not re.search(r"(?<![.])/(run|sys|proc|usr)/|\b(kill|chown|start-stop-daemon)\b", text)
    stub = r'''
fake_chown() { :; }
fake_sleep() { :; }
fake_kill() {
    echo "$*" >>events
    case "$1:$2" in
      -TERM:246|-TERM:247) [ -e blocked ] || rm ./proc/"$2"/exe ;;
      -HUP:247) : ;;
      *) exit 99 ;;
    esac
}
fake_start() {
    while [ "$1" != -x ]; do shift; done
    case "$2" in
      ./usr/sbin/avahi-daemon) label=avahi pid=247 ;;
      ./usr/sbin/wsdd2) label=wsdd2 pid=246 ;;
      *) exit 99 ;;
    esac
    echo "+$label" >>events
    printf '%s\n' "$pid" > "$runtime/$label.pid"
    ln -sf "$PWD/$2" ./proc/"$pid"/exe
}
'''
    return text.replace('case "$#:', stub + 'case "$#:')


def prepare(root, emu, fixtures):
    fixtures["fixture"](root, "s1")
    (root / "bin").mkdir()
    for pid in (246, 247):
        (root / f"proc/{pid}").mkdir()
    for name in ("wsdd2", "avahi-daemon"):
        write(root / f"usr/sbin/{name}", "")
    write(root / "run/interface", "eth0 10.0.2.15 dhcp\n")
    for dev in ("eth0", "eth1"):
        write(root / f"sys/class/net/{dev}/carrier", "1\n")
    write(root / "host", "TS-419\n")
    write(root / "lan", "1: eth0 inet 10.0.2.15/24\n")
    write(root / "webuid", "1002\n")
    write(root / "bin/id", '''#!/bin/sh
case "$*" in
    "-u") echo 0 ;;
    "-u revival-web") read -r uid <webuid && echo "$uid" ;;
    *) exit 22 ;;
esac
''', 0o700)
    for name, path in (("hostname", "host"), ("ip", "lan")):
        write(root / "bin" / name, "#!/bin/sh\n" +
              f'while IFS= read -r value; do echo "$value"; done <{path}\n', 0o700)
    for app in "awk mkdir flock ln stat ls grep cat mv rm mktemp chmod listener".split():
        dest = root / "bin" / app
        listener = root.parent / "listener"
        if emu:
            command = emu[:-1] + [str(listener)] if app == "listener" else emu + [app]
            write(dest, '#!/bin/sh\nexec ' + shlex.join(command) + ' "$@"\n', 0o700)
        else:
            path = listener if app == "listener" else shutil.which(app)
            if not path:
                raise SystemExit(f"Programma mancante: {app}")
            dest.symlink_to(path)
    write(root / "run/revival-observer-service/endpoint",
          "eth0 10.0.2.15 10.0.2.0/24 8675 nas.local\n", 0o644)
    tcp = root / "proc/net/tcp"
    https = fixtures["ROW"].replace(":01BD", ":21E3").replace(" 0 0 12345", " 1002 0 78305")
    write(tcp, tcp.read_text() + https)


def tcp_reads(root, text, row):
    """Measure only the HTTPS function on a regular file. Exclude the SMB helper."""
    fn = text[text.index("https_port()"):text.index("publish_service()")]
    write(root / "https", "set -eu\nexport PATH=./bin\n" + fn +
          "address_hex=0F02000A interface=eth0 address=10.0.2.15\nhttps_port\n")
    tcp = root / "proc/net/tcp"
    original = tcp.read_text()
    write(tcp, "0: 0F02000A:21E3 0 0A 0 0 0 1002\n" + row.replace(" 0A ", " 01 ") * 256)
    log = root / "reads"
    run = sp.run(["strace", "-qq", "-ff", "-yy", "-e", "trace=read", "-o", log,
                  "busybox", "sh", "https"], cwd=root, capture_output=True, timeout=5, check=True)
    assert run.stdout == b"8675\n"
    reads = [int(line.split(" = ")[-1]) for path in root.glob("reads.*")
             for line in path.read_text().splitlines() if str(tcp) + ">" in line]
    assert reads and min(reads) >= 0
    size = tcp.stat().st_size
    write(tcp, original)
    return dict(input=size, read=sum(reads))


def exercise(root, emu, fixtures, script, rollback):
    root.mkdir()
    prepare(root, emu, fixtures)
    text = adapt(script)
    write(root / "test", text)
    runtime = root / "run/revival-discovery"
    events = root / "events"
    web = root / "run/revival-observer-service/endpoint"
    tcp = root / "proc/net/tcp"
    webold, sockets = web.read_text(), tcp.read_text()
    current = runtime / "current"
    interface, lan, host = root / "run/interface", root / "lan", root / "host"
    https, smb = [runtime / "services" / name for name in ("https.service", "smb.service")]
    visible = (current, runtime / "avahi.conf", https, smb)
    results = {}

    def one(case, expected=None, action="refresh", rc=0, trace=False):
        write(events, "")
        command = (emu or ["busybox"]) + ["sh"]
        log = root / "strace"
        if trace and emu:
            command = emu[:-1] + ["-D", str(log), "-strace", emu[-1], "sh"]
        elif trace:
            command = ["strace", "-qq", "-f", "-e", "trace=clone,clone3,vfork,fork",
                       "-o", str(log)] + command
        run = sp.run(command + ["test", action], cwd=root, capture_output=True, timeout=8)
        out = " ".join(events.read_text().split())
        if run.returncode != rc or (expected is not None and expected != out):
            raise AssertionError((case, rc, run.returncode, expected, out, run.stderr[-900:]))
        values = [p.read_text() if p.exists() else None for p in visible]
        assert case not in results
        results[case] = (run.returncode, out, *values)
        if trace:
            if emu:
                return len(re.findall(rb"\b(?:vfork|fork|clone)\(", log.read_bytes()))
            return sum(bool(re.search(r"= [1-9][0-9]*$", x)) for x in log.read_text().splitlines())

    def identity():
        return [(p.stat().st_ino, p.stat().st_mtime_ns) for p in visible]

    one("boot", "+wsdd2 +avahi")
    old = identity()
    forks = one("stable", "", trace=True)
    assert identity() == old
    # Return to the unmodified script with the same state and live daemon identities.
    write(root / "test", adapt(rollback))
    one("rollback", "")
    assert identity() == old
    write(root / "test", text)
    for i, tail in enumerate(["", "\n\n", "\n"]):
        current.write_text(current.read_text().rstrip() + tail)
        one(f"current {i}", "")
    with (runtime / "lock").open("rb") as guard:
        fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        one("contended", "", rc=1)
    write(web, webold, 0o600)
    one("endpoint mode", "-HUP 247")
    write(web, webold, 0o644)
    one("endpoint restored", "-HUP 247")
    write(tcp, sockets.replace(" 1002 ", " 1003 "))
    one("foreign UID", "-HUP 247")
    write(tcp, sockets)
    one("listener recovered", "-HUP 247")
    write(tcp, sockets.replace("12345", "12346"))
    one("SMB foreign", "-TERM 246 -HUP 247")
    write(tcp, sockets)
    one("SMB recovered", "+wsdd2 -HUP 247")
    (root / "proc/247/exe").unlink()
    one("avahi dead", "+avahi")
    (root / "proc/246/exe").unlink()
    one("wsdd dead", "+wsdd2")
    read = None
    if not emu:
        read = tcp_reads(root, text, fixtures["ROW"])
        for value in ("0", "0900", "1023", "65536", "-1", "a", "655360"):
            write(web, webold.replace("8675", value), 0o644)
            one("invalid port " + value)
            assert not https.exists()
        for port in (1024, 32768, 65535, 8675):
            write(web, webold.replace("8675", str(port)), 0o644)
            write(tcp, sockets.replace("21E3", f"{port:04X}"))
            one(f"publish {port}", "-HUP 247")
            assert f"<port>{port}</port>" in https.read_text()
        # A failed rename must not expose partial XML or send a successful reload.
        before = identity()
        write(web, webold.replace("8675", "8676"), 0o644)
        write(tcp, sockets.replace("21E3", "21E4"))
        write(root / "test", text.replace("mv -f --", "false -f --"))
        one("failed publication", "", rc=1)
        assert before == identity()
        write(root / "test", text)
        one("publish after failure", "-HUP 247")
        write(web, webold, 0o644)
        write(tcp, sockets)
        one("original endpoint", "-HUP 247")
        for label in ("link", "hard", "long", "extra", "IP", "iface", "listener", "any", "state", "uid"):
            if label == "link":
                web.rename(root / "sym")
                web.symlink_to(root / "sym")
            elif label == "hard":
                os.link(web, root / "alias")
            elif label == "long":
                write(web, webold.replace("nas.local", "s" * 99), 0o644)
            elif label == "extra":
                write(web, webold.rstrip() + " z\n", 0o644)
            elif label == "IP":
                write(web, webold.replace(".15 ", ".12 "), 0o644)
            elif label == "iface":
                write(web, webold.replace("eth0", "eth1"), 0o644)
            elif label == "listener":
                write(tcp, sockets.replace("21E3", "21E4"))
            elif label == "any":
                write(tcp, sockets.replace("0F02000A:21E3", "00000000:21E3"))
            elif label == "state":
                write(tcp, sockets.replace(" 0A ", " 01 "))
            else:
                write(root / "webuid", "0\n")
            one(label)
            assert not https.exists()
            web.unlink()
            write(web, webold, 0o644)
            write(tcp, sockets)
            write(root / "webuid", "1002\n")
            one(label + " back")
            assert https.exists()
        for i, value in enumerate(("-a", "abc-", "a" * 64, "a.b", "bad name", "", "aé")):
            write(host, value + "\n")
            one(f"invalid host {i}")
            assert not current.exists()
        for i, value in enumerate(("a", "a" * 63, "TS-41x")):
            write(host, value + "\n")
            one(f"host {i}")
            assert current.read_text().endswith(value + "\n")
        write(interface, "eth0 192.168.10.1 static\n")
        one("unassigned")
        assert not current.exists()
        for ip in ("10.0.2.15", "192.168.10.1", "169.254.0.1", "172.16.0.1",
                   "172.31.0.1", "172.32.0.1", "8.8.8.8"):
            write(interface, f"eth1 {ip} link-local\n")
            write(lan, f"1: eth1 inet {ip}/16\n")
            one(ip)
            assert current.exists() == (ip not in ("172.32.0.1", "8.8.8.8"))
        write(lan, "1: eth0 inet 10.0.2.15/24\n")
        write(interface, "eth0 10.0.2.15 static\n")
        one("back")
    carrier = root / "sys/class/net/eth0/carrier"
    write(carrier, "0\n")
    one("offline", "-TERM 246 -TERM 247")
    write(carrier, "1\n")
    one("online", "+wsdd2 +avahi")
    write(root / "blocked", "x")
    one("failed stop", "-TERM 246", "stop", 1)
    (root / "blocked").unlink()
    one("stop", "-TERM 246 -TERM 247", "stop")
    one("idempotent stop", "", "stop")
    return forks, read, results


def compare(work, args, scripts, fixtures, arm):
    work.mkdir()
    cc = args.arm_cc if arm else "gcc"
    emu = []
    if arm:
        emu = [str(args.qemu), "-cpu", "arm926", "-L", str(args.arm_root), str(args.arm_busybox)]
    sp.run([cc, "-std=c11", "-Os", "-Wall", "-Wextra", "-Werror", "-s", '-DTEST_ROOT="."',
            SOURCE / "discovery-smb-listening.c", "-o", work / "listener"], check=True)
    ref, trial = scripts
    a, first, base = exercise(work / "base", emu, fixtures, ref, ref)
    b, last, changed = exercise(work / "trial", emu, fixtures, trial, ref)
    assert base == changed, [k for k in base if base[k] != changed[k]]
    assert a > b, (a, b)
    result = dict(cases=len(base), forks=[a, b],
                  state_sha256=sha256(json.dumps(base, sort_keys=True).encode()).hexdigest())
    if not arm:
        assert first["read"] == first["input"] == last["input"] > last["read"] > 0
        result.update(https_bytes=[first, last])
    return result


def main():
    if not __debug__:
        raise SystemExit("Il replay richiede Python senza -O")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--scratch", type=Path)
    for name in ("arm-cc", "qemu", "arm-root", "arm-busybox"):
        cli.add_argument("--" + name, type=lambda s: Path(s).absolute())
    args = cli.parse_args()
    inputs = (args.arm_cc, args.qemu, args.arm_root, args.arm_busybox)
    if any(inputs):
        if not all(inputs):
            cli.error("Servono --arm-cc, --qemu, --arm-root e --arm-busybox insieme")
        for tool in (args.arm_cc, args.qemu, args.arm_busybox):
            if not tool.is_file() or not os.access(tool, os.X_OK):
                cli.error(f"Eseguibile mancante: {tool}")
        if not (args.arm_root / "lib/ld-linux.so.3").is_file():
            cli.error("Manca il loader ARM EABI nella root fornita")
        pinned(args.arm_busybox, ARM_BUSYBOX)
    os.umask(0o077)
    os.environ["LC_ALL"] = "C"
    test = SOURCE / "test-smb-listening.py"
    pinned(test, FIXTURE)
    pinned(SOURCE / "discovery-smb-listening.c", HELPER)
    fixtures = runpy.run_path(str(test))
    with TemporaryDirectory(dir=args.scratch) as name:
        work = Path(name).absolute()
        os.environ["TMPDIR"] = str(work)
        scripts = versions(work)
        results = {"base": BASE, "trial": TRIAL, "patch": DIFF,
                   "host": compare(work / "host", args, scripts, fixtures, False)}
        if any(inputs):
            results["arm"] = compare(work / "arm", args, scripts, fixtures, True)
        print(json.dumps(results, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
