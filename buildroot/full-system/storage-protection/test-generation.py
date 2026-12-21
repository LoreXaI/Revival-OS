#!/usr/bin/env python3
"""Real flock, RAM handoff and recovery on synthetic paths only. No power calls."""
import argparse
import contextlib
import fcntl
import json
import os
from pathlib import Path
import runpy
import signal
import subprocess as sp
import tempfile
import time

Fixture = runpy.run_path(str(Path(__file__).with_name("test-storage-protection.py")))["Fixture"]


class Lab(Fixture):
    def __init__(self, path, command):
        super().__init__(path, command)
        self.policy(True)
        self.r = self.path / "run/revival-storage-protection"
        self.h = self.path / "run/revival-storage-health"
        self.r.mkdir()
        self.r.chmod(0o755)
        self.h.mkdir()
        self.hold = self.path / "var/lib/revival-state/storage-layout-hold"

    def read(self, name):
        return json.loads((self.r / name).read_bytes())

    def argv(self, *args):
        return self.command + list(args) + ["--fixture", str(self.path)]

    def call(self, *args, rc=0):
        result = sp.run(self.argv(*args), timeout=5)
        assert result.returncode == rc, (args, rc, result)

    def at(self, t):
        self.write("proc/uptime", f"{t}.00 0.00\n")

    def frame(self, t, temp=60, stamp=None):
        self.at(t)
        return f"{t}\n{self.disk(t if stamp is None else stamp, temp=str(temp))}\n"

    def start(self, t, temp=60, stamp=None, pause=False):
        data = self.frame(t, temp, stamp)
        proc = sp.Popen(["sh", "-ec", 'exec 8>"$1"; shift; exec "$@"', "sh",
                         self.h / "sample.lock", *self.argv("submit")],
                        stdin=sp.PIPE, env=dict(os.environ, **({"SYS01_PAUSE": "1"} if pause else {})))
        proc.stdin.write(data.encode())
        proc.stdin.close()
        return proc

    def send(self, t, temp=60, stamp=None, rc=0):
        with self.start(t, temp, stamp) as proc:
            assert proc.wait(timeout=5) == rc, (proc.returncode, rc, t)

    @contextlib.contextmanager
    def pause(self, t):
        p = self.start(t, pause=True)
        try:
            until = time.monotonic() + 5
            while time.monotonic() < until:
                pid, status = os.waitpid(p.pid, os.WNOHANG | os.WUNTRACED)
                if pid:
                    assert os.WIFSTOPPED(status), status
                    break
                time.sleep(.01)
            else:
                raise TimeoutError("test-only barrier")
            yield p
        finally:
            if p.poll() is None:
                p.kill()
            p.wait(timeout=3)

    def shutdown(self):
        return (self.r / "gate").read_text().split()[-1] == "1"

    def complete(self, stamps):
        h = self.read("history")
        rows = h["receipts"]
        ids = [row["id"] for row in rows]
        assert [row["input_uptime"] for row in rows] == stamps, rows
        assert sorted(set(ids)) == ids and h["evaluated_id"] == ids[-1]
        assert not (self.r / "pending").exists()
        if rows[-1]["current"]:
            assert self.read("status.json")["evaluated_generation"] == ids[-1]
        return rows


def concurrent(f):
    with f.pause(100) as p:
        f.send(160, rc=75)
        f.send(161, 28, rc=75)
        assert len(f.read("pending")) == 3 and not (f.r / "gate").exists()
        p.send_signal(signal.SIGCONT)
        assert p.wait(timeout=5) == 0
    rows = f.complete([100, 160, 161])
    assert [r["current"] for r in rows] == [False, False, True]
    assert rows[1]["reason"] == "protective-shutdown" and not f.shutdown()
    assert f.read("history")["last_confirmed"] == rows[1]
    assert not (f.r / "shutdown-episode").exists()


def killed(f):
    with f.pause(100) as p:
        f.send(160, rc=75)
        p.kill()
        assert p.wait(timeout=5) == -signal.SIGKILL
    f.call("drain")
    f.complete([100, 160])
    assert f.shutdown()


def changed(f):
    f.send(100)
    with f.pause(160) as p:
        f.policy(False)
        p.send_signal(signal.SIGCONT)
        assert p.wait(timeout=5) == 1
    assert len(f.read("pending")) == 1 and not f.shutdown()
    f.call("drain")
    assert not f.complete([100, 160])[-1]["policy_match"] and not f.shutdown()


def changed_waiting(f):
    # The wall-clock wait here only orders the two processes. Reproduce
    # commit_policy's rename *after* the evaluator is waiting for handoff.
    f.send(100)
    with f.pause(160) as p:
        with (f.r / "handoff.lock").open("a") as admission:
            fcntl.flock(admission, fcntl.LOCK_EX | fcntl.LOCK_NB)
            p.send_signal(signal.SIGCONT)
            until = time.monotonic() + 3
            while time.monotonic() < until:
                if "lock" in Path(f"/proc/{p.pid}/wchan").read_text():
                    break
                time.sleep(.005)
            else:
                raise TimeoutError("cannot observe evaluator waiting at handoff")
            policy = f.path / "var/lib/revival-state/storage-protection"
            new = policy.with_suffix(".new")
            new.write_text("v1 false 55 - - - -\n")
            new.chmod(0o600)
            new.replace(policy)
        assert p.wait(timeout=5) == 1
    assert len(f.read("pending")) == 1 and not f.shutdown()
    assert not (f.r / "shutdown-episode").exists()
    f.call("drain")
    assert not f.complete([100, 160])[-1]["policy_match"] and not f.shutdown()


def manual(f):
    f.send(100)
    with f.pause(160) as p:
        f.hold.touch()
        p.send_signal(signal.SIGCONT)
        assert p.wait(timeout=5) == 0
    assert not f.shutdown()


def replaced(f):
    f.send(100)
    with f.pause(160) as p:
        f.write("sys/class/block/sdb/diskseq", "90\n")
        p.send_signal(signal.SIGCONT)
        assert p.wait(timeout=5) == 1
    assert not f.shutdown()
    f.call("drain")
    f.complete([100, 160])
    assert not f.shutdown()


def supersede(f):
    with (f.r / "evaluate.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        f.send(100, rc=75)
        f.send(160, rc=75)
        f.send(161, 28, rc=75)
        f.call("drain", rc=75)
        # Queue is independent of the mutable published cache.
        (f.h / "protection-input").write_text(f.frame(162))
    f.call("drain")
    rows = f.complete([100, 160, 161])
    assert rows[1]["mode"] == "shutdown" and not f.shutdown()
    assert (f.h / "protection-input").read_text() == f.frame(161, 28)


def episode(f):
    f.send(100)
    f.send(150, stamp=100)
    assert not f.shutdown()
    f.send(160)
    assert f.shutdown()
    token = (f.r / "shutdown-episode").read_text().strip()
    f.call("authorize", token, rc=1)
    reservation, attempt = f.r / "power-reservation", f.r / "power-attempt"
    reservation.write_text(token + "\n")
    with (f.path / "run/revival-raid-startup.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        f.call("authorize", token, rc=75)
    assert reservation.exists() and not attempt.exists()
    f.call("authorize", "1", rc=1)
    with (f.r / "evaluate.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        f.call("evaluate", rc=75)
        f.call("authorize", token, rc=1)
    f.call("drain")
    assert reservation.exists() and not attempt.exists()
    f.hold.touch()
    f.at(165)
    f.call("authorize", token, rc=1)
    f.call("evaluate")
    assert not f.shutdown()
    f.hold.unlink()
    f.at(170)
    f.call("evaluate")
    assert f.shutdown() and str(f.read("history")["shutdown_episode"]) == token
    f.call("authorize", token)
    assert not reservation.exists() and attempt.read_text().strip() == token
    reservation.write_text(token + "\n")
    f.call("authorize", token, rc=1)
    f.at(191)
    f.call("authorize", token, rc=1)
    f.call("evaluate")
    assert not f.shutdown()
    f.send(192, stamp=160)
    assert not f.shutdown()
    f.send(200)
    assert f.shutdown() and str(f.read("history")["shutdown_episode"]) == token
    # Isolate the last two refusal checks from duplicate detection.
    attempt.unlink()
    f.policy(False)
    f.call("authorize", token, rc=1)
    f.policy(True)
    f.write("sys/class/block/sdb/diskseq", "42\n")
    f.call("authorize", token, rc=1)
    f.send(210)
    assert not f.shutdown()


def rearm(f):
    f.policy(False)
    f.send(100)
    f.send(160)
    assert not f.shutdown()
    f.policy(True)
    f.at(165)
    f.call("evaluate")
    assert not f.shutdown()
    f.send(190)
    assert f.shutdown()
    f.send(191, stamp=160)
    assert not f.shutdown()


def retry(f):
    (f.r / "status.json").mkdir()
    f.send(100, rc=1)
    assert not (f.r / "history").exists()
    orphan = (f.r / "pending").read_bytes()
    (f.r / "status.json").rmdir()
    f.call("drain")
    f.complete([100])
    saved = (f.r / "history").read_bytes()
    # Death after the durable-in-RAM receipt, before dequeue.
    (f.r / "pending").write_bytes(orphan)
    f.call("drain")
    assert (f.r / "history").read_bytes() == saved
    f.complete([100])
    old = json.loads(orphan)
    old[0]["id"] -= 1
    (f.r / "pending").write_text(json.dumps(old))
    f.call("drain", rc=1)
    (f.r / "pending").write_bytes(b'[{"id":7}]')
    f.call("drain", rc=1)
    assert (f.r / "history").read_bytes() == saved


def expired(f):
    with (f.r / "evaluate.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        f.send(100, rc=75)
        f.send(160, rc=75)
    f.at(500)
    f.call("drain")
    assert all(row["expired"] for row in f.complete([100, 160]))
    assert not f.shutdown()
    assert f.read("history")["last_expired"]["input"].startswith("160\n")


def full(f):
    with (f.r / "evaluate.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        for t in range(100, 164, 2):
            f.send(t, rc=75)
        f.send(164, 28, rc=77)
    assert len(f.read("pending")) == 32 and (f.r / "overflow").exists()
    f.call("drain")
    assert not any(row["current"] for row in f.complete(list(range(100, 164, 2))))
    assert not (f.r / "gate").exists()
    f.send(165, 28)
    assert not f.shutdown() and not (f.r / "overflow").exists()


def locks(f):
    assert sp.run(f.command + ["try-lock", "8"], close_fds=True).returncode == 1
    f.call("submit", rc=1)
    with (f.r / "handoff.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        f.call("drain", rc=75)
    for name in ("maintenance", "shutdown"):
        marker = f.path / "run/revival-supervision" / name
        marker.touch()
        f.call("drain", rc=76)
        marker.unlink()
    (f.r / "evaluate.lock").unlink()
    (f.r / "evaluate.lock").mkdir()
    f.send(100, rc=1)
    assert not (f.r / "history").exists()
    (f.r / "evaluate.lock").rmdir()
    f.send(101)
    with (f.r / "evaluate.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        f.call("evaluate", rc=75)
    row, = f.read("pending")
    row["interval"] = 300
    (f.r / "pending").write_text(json.dumps([row]))
    with (f.path / "run/revival-raid-startup.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        f.call("drain", rc=75)
        assert f.complete([101, 101])[-1]["capacity_rc"] == 75
        f.send(102)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--barrier", action="store_true", help="host build with -DSYS01_TEST")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    assert args.command
    cases = [supersede, episode, rearm, retry, expired, full, locks]
    if args.barrier:
        cases += [concurrent, killed, changed, changed_waiting, manual, replaced]
    for case in cases:
        with tempfile.TemporaryDirectory() as root:
            case(Lab(root, args.command))
        print("PASS", case.__name__)
