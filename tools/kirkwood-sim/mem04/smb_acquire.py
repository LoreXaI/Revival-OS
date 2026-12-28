# SPDX-License-Identifier: GPL-3.0-or-later
"""MEM-04 isolated SMB. Use the QK-W02 guest, proxy, capture and integrity checks."""
import base64
import gzip
import json
import os
import re
import signal
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch
from sim07c.half import FILTER, PROBE, check, digest

HERE = Path(__file__).resolve().parent
MIB = 1048576
COUNT = 6
ORDER = "P" + "A" + "ABBAABBA" + "A"
WINDOW = 65535
FIELDS = ("start_ns", "return_ns", "cpu_ns", "offer", "accepted", "errno",
          "sndbuf", "charge", "out", "nsd", "iov", "nonblock")


def acquire(work, index):
    # Fresh interpreter under qk01, as in SIM-07C G11.
    from eth06.qk_tcp import window_limit as base
    from eth06.qk_tcp import probe_window as probe
    import net_guest
    import services
    os.umask(0o077)
    check(0 <= index < len(ORDER), "index")
    arm = ORDER[index]
    tag = f"sm{index:02}"
    path = work / tag
    check(digest(Path(base.__file__)) == FILTER and digest(Path(probe.__file__)) == PROBE, "QK-W02")
    check(digest(work / "plan.md") == digest(HERE / "SMB.md"), "plan")
    signal.signal(signal.SIGTERM, probe.stop)
    signal.signal(signal.SIGALRM, probe.stop)
    signal.alarm(145)
    start = services.Services.smb
    close = services.Services.stop_smb
    mark = net_guest.mark
    obs = dict(index=index, arm=arm, observer=digest(work / "smb.so"),
               source=digest(HERE / "smb.c"), runner=digest(Path(__file__)))
    launcher = "/usr/sbin/revival-smb-read-only"
    template = services.TEMPLATE
    limit = "/proc/sys/net/core/wmem_max"
    options = "TCP_NODELAY" + ("" if arm == "A" else " SO_SNDBUF=1048576")

    def ceiling(ctx):
        return int(re.search(r"(?m)^(\d+)$", ctx.sh("cat " + limit))[1])

    def setup(self, ctx, cap):
        sh = ctx.sh
        obs["initial_wmem_max"] = ceiling(ctx)
        if arm != "P" and obs["initial_wmem_max"] < MIB:
            sh(f"echo {MIB} >{limit}")
        obs["wmem_max"] = ceiling(ctx)
        print("Guest wmem_max", obs["initial_wmem_max"], obs["wmem_max"])
        encoded = base64.b64encode(gzip.compress((work / "smb.so").read_bytes(), mtime=0)).decode()
        for i in range(0, len(encoded), 700):
            sh(f"echo {encoded[i:i+700]} >>/run/qk.b64")
        sh("base64 -d /run/qk.b64 | gunzip >/run/qk.so && "
           f"echo '{obs['observer']}  /run/qk.so' | sha256sum -c - && "
           "chmod 755 /run/qk.so && : >/run/qk.smblog && chown revival:revival /run/qk.smblog && chmod 600 /run/qk.smblog")
        # Only the temporary guest launcher after its normal environment reset.
        sh("sed '/^        exec start-stop-daemon -S /i\\        export LD_PRELOAD=/run/qk.so' "
           f"{launcher} >/run/qk.launch && grep -q 'export LD_PRELOAD=' /run/qk.launch && "
           f"chmod 700 /run/qk.launch && mount --bind /run/qk.launch {launcher}")
        sh(f"sed '/^\\[global\\]$/a\\    socket options = {options}' /run/qk.template "
           f">/run/qk.variant && mount --bind /run/qk.variant {template}")
        hashes = start(self, ctx, cap)
        sh(f"grep -Fx '    socket options = {options}' /run/revival-smb/smb-read-only.conf && "
           "grep -q 'qk.so' /proc/$(cat /run/revival-smb/managed.pid)/maps")
        return hashes

    def stop(self, sh):
        active = bool(self.cap)
        close(self, sh)
        if active:
            sh(f"umount {template} && umount {launcher} && echo {obs['initial_wmem_max']} >{limit}")

    samples = 0

    def edge(ctx):
        nonlocal samples
        if not samples:
            ctx.sh(": >/run/qk.smblog")
            obs["begin"] = net_guest.sample(ctx)
        result = mark(ctx)
        samples += 1
        if samples == 2*(COUNT+1):
            obs["end"] = net_guest.sample(ctx)
            raw = ctx.sh("cat /run/qk.smblog")
            obs["calls"] = [[int(v) for v in line[2:].split()] for line in raw.splitlines() if line.startswith("M ")]
            (path / "socket.json").write_text(json.dumps(obs, sort_keys=True) + "\n")
            print("sendmsg",len(obs["calls"]),obs["calls"][:2])
            check(obs["calls"], "missing instrumentation")
        return result

    from smbprotocol.connection import Connection
    decrypt = Connection._decrypt
    tcp_shape = probe.tcp_shape
    pending = []
    messages = []
    # G11 expects only one SMB result. Count authenticated interim READ replies
    # separately and include their bytes when checking the entire packet stream.
    def decode(conn, message):
        clear = decrypt(conn, message)
        if int.from_bytes(clear[12:14], "little") == 8:
            mid = clear[24:32]
            status = int.from_bytes(clear[8:12], "little")
            if status == 0x103:
                check(not pending and probe.lengths[-1] == (125, 73) and len(clear) == 73,
                      "STATUS_PENDING geometry")
                pending.append(mid)
                probe.lengths.pop()
            else:
                check(not status and (not pending or pending == [mid]), "READ reply")
                messages.append(len(pending))
                pending.clear()
        return clear

    def shape(ctx, rows):
        check(len(messages) == COUNT+1 and not pending, "authenticated replies")
        for r, k in zip(rows, messages, strict=True):
            r["pending"] = k
            r["direct_tcp_B"] += k*129
        return tcp_shape(ctx, rows)

    plan = {"mtu": 1488, "runs": [{"id": tag, "advertised_B": WINDOW}]}
    with patch.object(services.Services, "smb", setup), patch.object(services.Services, "stop_smb", stop), \
         patch.object(net_guest, "mark", edge), patch.object(probe, "sizes", [MIB]*COUNT), \
         patch.object(Connection, "_decrypt", decode), patch.object(probe, "tcp_shape", shape), \
         patch.object(base, "PLAN", digest(work / "plan.md")):
        base.run(plan, tag, path)
