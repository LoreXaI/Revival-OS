"""Read-only Ethernet bench observations. No host configuration or SSH targets."""
from contextlib import contextmanager
from dataclasses import dataclass
import os
import re
import select
import subprocess
import threading
import time

IRQ_LIMIT = 5500
# Request interval, maximum silence, startup deadline in seconds.
TIMINGS = {"irq": (1, 3, 8), "health": (4, 9, 10)}
STAGES = {"storage", "thermal-maintenance", "listener", "clients", "identity",
          "kernel", "carrier", "interrupts", "spurious", "uptime"}
SMART = re.compile(r"(passed|failed|unknown),(good|attention|degrading|critical|unknown),([0-9]+|-)")
OBS = re.compile(r"([0-9]+)\.([0-9]{2}),([0-9]+|-),([0-9]+),([0-9]+),([0-9]+)")


def proc_sample(vector, *, irq=True):
    """Emit shell statements for one CPU, matching the Kirkwood build."""
    if type(vector) is not int or vector < 0:
        raise ValueError("invalid IRQ vector")
    count = f"""stage=interrupts
irq=$(awk -v v={vector}: '$1==v && $NF=="eth0" {{print $2; n++}} END{{exit n!=1}}' /proc/interrupts)
""" if irq else "irq=-\n"
    return """stage=uptime
read -r uptime rest </proc/uptime
""" + count + f"""stage=spurious
{{
    read -r label count
    test "$label" = count
    read -r label unhandled
    test "$label" = unhandled
    read -r label last unit
    test "$label:$unit" = last_unhandled:ms
}} </proc/irq/{vector}/spurious
obs="$uptime,$irq,$count,$unhandled,$last"
"""


def heartbeat(body):
    """Report the failed stage before set -e closes the remote stream."""
    return r"""set -eu
while IFS= read -r seq; do
    case "$seq" in ''|*[!0-9]*) exit 2;; esac
    (
        stage=storage
        trap 'rc=$?; if test "$rc" -ne 0; then echo "$seq fail=$stage,$rc"; fi' 0
""" + body + "\n    )\ndone\n"


@dataclass(frozen=True)
class Sample:
    uptime_cs: int
    irq: int | None
    count: int
    unhandled: int
    last_ms: int

    @classmethod
    def parse(cls, raw, channel):
        match = OBS.fullmatch(raw)
        if not match or (match[3] == "-") != (channel == "health"):
            raise ValueError("invalid observation")
        return cls(int(match[1])*100 + int(match[2]),
                   None if match[3] == "-" else int(match[3]),
                   int(match[4]), int(match[5]), int(match[6]))

    def compare(self, previous, baseline):
        # Only /proc/interrupts is cumulative. These three spurious fields
        # can roll, restart or be cleared independently of the vector.
        row = dict(nas_uptime_cs=self.uptime_cs, irq=self.irq, count=self.count,
                   unhandled=self.unhandled, last_unhandled_ms=self.last_ms)
        reasons = []
        prev = previous or baseline
        if self.unhandled < prev.unhandled:
            change = "cleared" if not self.unhandled else "decreased"
        elif self.unhandled > prev.unhandled:
            change = "one-observed" if self.unhandled == 1 else "increased"
        else:
            change = "unchanged"
        row.update(unhandled_state=change, count_decreased=self.count < prev.count,
                   last_changed=self.last_ms != prev.last_ms)
        if self.unhandled != baseline.unhandled:
            reasons.append("unhandled-" + change)
        if self.last_ms != baseline.last_ms:
            reasons.append("last-unhandled-changed")
        if previous is None:
            if self.uptime_cs < baseline.uptime_cs:
                reasons.append("uptime-regression")
            if self.irq is not None and baseline.irq is not None and self.irq < baseline.irq:
                reasons.append("irq-counter-regression")
        else:
            elapsed = self.uptime_cs - previous.uptime_cs
            if elapsed <= 0:
                reasons.append("nonadvancing-uptime")
            if self.irq is not None:
                delta = self.irq - previous.irq
                if delta < 0:
                    reasons.append("irq-counter-regression")
                elif elapsed > 0:
                    row.update(irq_delta=delta, elapsed_cs=elapsed, irq_per_s=100*delta/elapsed)
                    # Compare exact centiseconds, including the 5500/s boundary.
                    if 100*delta > IRQ_LIMIT*elapsed:
                        reasons.append("irq-rate-limit")
                        row["limit"] = IRQ_LIMIT
        if reasons:
            row.update(failure=reasons[0], reasons=reasons)
        return row


def decode(raw, channel, seq, key, baseline, previous):
    words = raw.decode("ascii").split(" ")
    if words[0] != str(seq) or len(words) < 2:
        raise ValueError("invalid sequence")
    error = re.fullmatch(r"fail=([a-z-]+),([1-9][0-9]{0,2})", words[1])
    if error and len(words) == 2 and error[1] in STAGES:
        return None, dict(failure="remote-" + error[1], remote_rc=int(error[2]))
    if len(words) != (3 if channel == "irq" else 5) or not words[-1].startswith("obs="):
        raise ValueError("invalid fields")
    smart = []
    for field in words[2:-1]:
        match = SMART.fullmatch(field)
        if not match:
            raise ValueError("invalid health field")
        fw, state, age = match.groups()
        smart.append(dict(firmware=fw, health=state, age_s=None if age == "-" else int(age)))
    sample = Sample.parse(words[-1][4:], channel)
    row = sample.compare(previous, baseline)
    row["smart"] = smart
    if words[1] != key:
        row.setdefault("reasons", []).append("identity-mismatch")
        row.setdefault("failure", "identity-mismatch")
    return sample, row


def monitor(p, channel, key, baseline, halt, ready, cancel, events):
    period, silence, _ = TIMINGS[channel]
    last = due = time.monotonic()
    previous = sent = None
    seq = 0
    buf = b""
    try:
        # Drain an in-flight reply on normal shutdown. Never send another.
        while sent is not None or not halt.is_set():
            now = time.monotonic()
            if now >= last + silence:
                raise TimeoutError
            if sent is None and now >= due:
                seq += 1
                sent = now
                p.stdin.write(f"{seq}\n".encode())
                p.stdin.flush()
                due = sent + period
            timeout = min(.2, last + silence - now)
            if sent is None:
                timeout = min(timeout, due - now)
            if not select.select([p.stdout], [], [], timeout)[0]:
                continue
            block = os.read(p.stdout.fileno(), 257)
            received = time.monotonic()
            if not block:
                if buf:
                    raise ValueError("truncated")
                raise EOFError
            buf += block
            if sent is None or len(buf) > 256:
                raise ValueError("unsolicited or oversized")
            if b"\n" not in buf:
                continue
            if buf.count(b"\n") != 1 or not buf.endswith(b"\n"):
                raise ValueError("invalid framing")
            current, row = decode(buf[:-1], channel, seq, key, baseline, previous)
            row.update(sample=seq, host_send_s=sent, host_reply_s=received, client_s=received)
            if received >= last + silence:
                row.setdefault("reasons", [row["failure"]] if "failure" in row else []).append("heartbeat-expired")
                row.setdefault("failure", "heartbeat-expired")
            events.append(row)
            if "failure" in row:
                cancel.set()
                ready.set()
                return
            if channel == "health" or previous is not None:
                ready.set()
            previous = current
            sent, buf, last = None, b"", received
    except Exception as exc:
        reason = ("heartbeat-expired" if isinstance(exc, TimeoutError) else
                  "malformed-heartbeat" if isinstance(exc, ValueError) else
                  "ssh-eof" if isinstance(exc, EOFError) else
                  "ssh-io" if isinstance(exc, OSError) else "observer-error")
        events.append(dict(failure=reason, error=type(exc).__name__, request=seq,
                           host_send_s=sent, client_s=time.monotonic()))
        cancel.set()
        ready.set()


@contextmanager
def watching(argv, channel, key, baseline, cancel, save, stop):
    """Run one observer. Persist only bounded, validated fields and exit state."""
    events = []
    ready, halt = threading.Event(), threading.Event()
    _, silence, startup = TIMINGS[channel]
    try:
        p = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, bufsize=0)
    except OSError:
        cancel.set()
        save([dict(failure="ssh-start", client_s=time.monotonic())], None)
        raise
    thread = threading.Thread(target=monitor,
        args=(p, channel, key, baseline, halt, ready, cancel, events))
    try:
        thread.start()
        if not ready.wait(startup):
            events.append(dict(failure="startup-timeout", client_s=time.monotonic()))
            cancel.set()
        if cancel.is_set():
            raise RuntimeError(f"{channel} guard unavailable")
        yield
    finally:
        halt.set()
        if thread.ident is not None:
            thread.join(timeout=silence+1)
        p.stdin.close()
        try:
            p.wait(timeout=3)
        except subprocess.TimeoutExpired:
            cancel.set()
            events.append(dict(failure="ssh-close-timeout", client_s=time.monotonic()))
            stop(p)
        p.stdout.close()
        if thread.is_alive() or p.returncode != 0:
            cancel.set()
            cause = ("observer-alive" if thread.is_alive() else
                     "ssh-error" if p.returncode == 255 else "remote-exit")
            if events and "failure" in events[-1] and cause == "remote-exit":
                events[-1]["rc"] = p.returncode
            else:
                events.append(dict(failure=cause, rc=p.returncode, client_s=time.monotonic()))
        save(events, p.returncode)
    if cancel.is_set():
        raise RuntimeError(f"{channel} guard interrupted")
