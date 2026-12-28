# SPDX-License-Identifier: GPL-3.0-or-later
"""MEM-04 isolated SMB. Use the QK-W02 guest, proxy, capture and integrity checks."""
import shutil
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
ORDER = "A" + "ABBAABBA" + "A"
WINDOW = 65535
def source_hash():
    return sha256(Path(__file__).read_bytes().split(b"\n# Offline replay")[0]).hexdigest()


def acquire(work, index):
    # Fresh interpreter under qk01, as in SIM-07C G11.
    from eth06.qk_tcp import window_limit as base
    from eth06.qk_tcp import probe_window as probe
    import net_guest
    import services
    os.umask(0o077)
    check(0 <= index < len(ORDER), "index")
    check(shutil.disk_usage(work).free > 1073741824, "space")
    arm = ORDER[index]
    tag = f"sm{index:02}"
    path = work / tag
    check(digest(Path(base.__file__)) == FILTER and digest(Path(probe.__file__)) == PROBE, "QK-W02")
    check(digest(work / "plan.md") == digest(HERE / "PLAIN.md"), "plan")
    signal.signal(signal.SIGTERM, probe.stop)
    signal.signal(signal.SIGALRM, probe.stop)
    signal.alarm(145)
    start = services.Services.smb
    close = services.Services.stop_smb
    mark = net_guest.mark
    obs = dict(index=index, arm=arm, runner=source_hash())
    template = services.TEMPLATE
    limit = "/proc/sys/net/core/wmem_max"
    options = "TCP_NODELAY" + ("" if arm == "A" else " SO_SNDBUF=1048576")

    def ceiling(ctx):
        return int(re.search(r"(?m)^(\d+)$", ctx.sh("cat " + limit))[1])

    def setup(self, ctx, cap):
        sh = ctx.sh
        obs["initial_wmem_max"] = ceiling(ctx)
        if obs["initial_wmem_max"] < MIB:
            sh(f"echo {MIB} >{limit}")
        obs["wmem_max"] = ceiling(ctx)
        print("Guest wmem_max", obs["initial_wmem_max"], obs["wmem_max"])
        check(obs["wmem_max"] == MIB, "paired ceiling")
        sh(f"sed '/^\\[global\\]$/a\\    socket options = {options}' /run/qk.template "
           f">/run/qk.variant && mount --bind /run/qk.variant {template}")
        hashes = start(self, ctx, cap)
        sh(f"grep -Fx '    socket options = {options}' /run/revival-smb/smb-read-only.conf && "
           "! grep -q 'qk.so' /proc/$(cat /run/revival-smb/managed.pid)/maps")
        return hashes

    def stop(self, sh):
        active = bool(self.cap)
        close(self, sh)
        if active:
            sh(f"umount {template} && echo {obs['initial_wmem_max']} >{limit}")

    samples = 0

    def edge(ctx):
        nonlocal samples
        if not samples:
            obs["begin"] = net_guest.sample(ctx)
        result = mark(ctx)
        samples += 1
        if samples == 2*(COUNT+1):
            obs["end"] = net_guest.sample(ctx)
            (path / "socket.json").write_text(json.dumps(obs, sort_keys=True) + "\n")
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

# Offline replay
from statistics import median
from . import smb

PLAN = "8ac466d0abb3412e8882791f3056ae5cf1884654f14a6d38adf1e4113a227bf4"
CONFIG = {
    "A":"3c06436a9595592f9ea9e0c9e0625070035826217f727a1562228cf7f783bd5f",
    "B":"15e78bccd89d107c42edae87a5f7ce9d8d2636fac602312f8be5deea10fac2ab",
}


def extract(work):
    check(digest(work/"plan.md") == PLAN, "plan")
    cases = [smb.read_case(work/f"sm{i:02}", PLAN) for i in range(len(ORDER))]
    return dict(schema="mem04-plain-v1", plan=PLAN, cases=cases)


def inspect(case, index):
    obs = case["socket"]
    arm = ORDER[index]
    check(obs["index"] == index and obs["arm"] == arm and obs["runner"] == source_hash()
          and obs["initial_wmem_max"] == 180224 and obs["wmem_max"] == MIB
          and "calls" not in obs and "observer" not in obs, "guest")
    service = case["service"]
    check(service["hashes"]["smbd"] == smb.SMBD and service["encrypted"]
          and service["dialect"] == "SMB3.1.1" and service["cap_B"] == 8*MIB
          and service["hashes"]["effective_config"] == CONFIG[arm], "service")
    rows = []
    for r,size in zip(case["reads"], [MIB+136]*COUNT+[152], strict=True):
        check(r["pending"] in (0,1) and 0 <= r["first_us"] <= r["last_us"]
              and r["elapsed_ns"] > 0, "reply")
        bias = r["pending"]*129
        ends = smb.stream(r, size+bias)
        check(not bias or ends.get(129) == 129, "pending")
        if size == 152:
            continue
        rows.append(dict(elapsed_ms=r["elapsed_ns"]/1e6, pending=r["pending"],
                         first_us=r["first_us"], last_us=r["last_us"],
                         first_boundary=ends.get(bias+65535)==375,
                         last_B=ends[size+bias], short375=sum(n == 375 for n in ends.values())))
    def delta(k):
        return obs["end"][k]-obs["begin"][k]
    clean = all(delta("eth0_"+s)==0 for s in ("rx_err","tx_err","rx_drop","tx_drop"))
    busy = sum(delta("cpu_"+s) for s in ("user","nice","system","irq","softirq"))*10
    duration = sum(r["elapsed_ms"] for r in rows)
    check(busy>0, "CPU interval")
    return dict(index=index, arm=arm, reads=rows, clean=clean, busy_ms=busy,
                elapsed_ms=duration, MiB_s=COUNT*1000/duration,
                p95_ms=max(r["elapsed_ms"] for r in rows),
                first_ms=rows[0]["elapsed_ms"], later_ms=duration-rows[0]["elapsed_ms"],
                available_KiB=delta("MemAvailable_KiB"), pending=sum(r["pending"] for r in rows))


def report(data):
    from hashlib import shake_256
    check(data["schema"]=="mem04-plain-v1" and data["plan"] == PLAN == digest(HERE/"PLAIN.md"),
          "schema or plan")
    cases = data["cases"]
    check(len(cases)==len(ORDER), "order")
    fixture = shake_256(b"ETH-06/QK-SMB/01").digest(COUNT*MIB+16)
    for x in cases:
        setup = x["setup"]
        check(setup==cases[0]["setup"] and setup["images"]["kernel"]==smb.KERNEL
              and setup["images"]["root"]==smb.ROOT and setup["samba"]=="4.22.11"
              and setup["driver"]=="8139cp", "inputs")
        check(x["service"]["sha256"] == sha256(fixture).hexdigest() and
              x["service"]["fixture_B"]==len(fixture) and
              all(r["sha256"] == sha256(fixture[i*MIB:(i+1)*MIB]).hexdigest()
                  for i,r in enumerate(x["reads"])), "content")
    runs = [inspect(c,i) for i,c in enumerate(cases)]
    first, last = runs[0], runs[-1]
    controls = dict(time=abs(last["elapsed_ms"]-first["elapsed_ms"])<=first["elapsed_ms"]*.05,
                    cpu=abs(last["busy_ms"]-first["busy_ms"])<=max(20,first["busy_ms"]*.1),
                    clean=first["clean"] and last["clean"])
    pairs = [sorted(runs[i:i+2],key=lambda r:r["arm"]) for i in range(1,9,2)]
    valid = [(a,b) for a,b in pairs if a["clean"] and b["clean"]]
    check(valid, "no complete pair")
    changes = {k:median(100*(b[k]/a[k]-1) for a,b in valid)
               for k in ("MiB_s","elapsed_ms","busy_ms","first_ms","later_ms","p95_ms")}
    p95_delta = median(b["p95_ms"]-a["p95_ms"] for a,b in valid)
    wins = sum(b["MiB_s"]>a["MiB_s"] and b["busy_ms"]<a["busy_ms"] for a,b in valid)
    return dict(runs=runs, controls=controls, pairs=len(valid), change_pct=changes,
                service_wins=wins, p95_delta_ms=p95_delta,
                service_pass=all(controls.values()) and wins>=3 and changes["MiB_s"]>=5
                and changes["busy_ms"]<=-5 and p95_delta<=max(1,.1*median(a["p95_ms"] for a,b in valid)))
