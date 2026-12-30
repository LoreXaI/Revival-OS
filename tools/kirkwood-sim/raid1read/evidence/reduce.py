#!/usr/bin/env python3
"""RAID1-READ-01. Solo letture di oggetti Git locali. JSON deterministico su stdout."""
import argparse
from hashlib import sha256
import json
from math import isclose, ceil
from pathlib import Path
import subprocess
import os

os.environ["GIT_NO_LAZY_FETCH"] = "1"
os.environ["GIT_NO_REPLACE_OBJECTS"] = "1"

C = "a6c926c692ec84652811d394b080033b810ccab5"
S = "287551204b0400c9466209b3c3c659bc388af78f"
U = "11f62d77d875f4bd9d5f309120771cd2bef9480f"
M = "cde24dfb2c6046bbd2210ba141eaf0aff283e4ce"
W = "wiki/docs/testing/"
pins = {}


def need(cond, message):
    if not cond:
        raise ValueError(message)


def source(ref, path):
    key = ref + ":" + path
    blob = subprocess.check_output(["git", "show", key])
    pins[key] = sha256(blob).hexdigest()
    return blob


def data(ref, path):
    return json.loads(source(ref, W + "evidence/" + path + ".json"))


def phy(path):
    return data(C, "opt-02-phy/" + path)


def check():
    base = "raid1-opt-02/v6/"
    ref = data(U, base + "factorial")["windows"]["REF"]
    start, stop = ref["range_KiB"]
    need(isclose((stop-start)/1024/ref["seconds"], ref["MiB_s"]), "REF")
    archive = data(U, base + "u-solo")
    rows, total = archive["intervals"], archive["total"]
    dt = sum(i["span_s"] for i in rows)
    dose = sum(i["dose_MiB"] for i in rows)
    need(len(rows) == 8 and isclose(dt, total["span_s"]) and dose == total["dose_MiB"], "U02")
    edges = [i["progress_KiB"] for i in rows]
    need(all(a[1] == b[0] for a, b in zip(edges, edges[1:]))
         and all((a[1]-a[0])/1024 == i["dose_MiB"] for a, i in zip(edges, rows)), "progressione")
    ticks = [sum(k) for k in zip(*(i["ticks"] for i in rows))]
    busy = sum(ticks) - ticks[3] - ticks[4]
    need(ticks == total["ticks"] and isclose(busy*10/dose, total["cpu_ms_MiB"]), "CPU")
    members = []
    for idx, member in enumerate(total["members"]):
        counters = {k: sum(i["members"][idx][k] for i in rows)
                    for k in ("read_sectors", "read_ops", "merged")}
        need(all(counters[k] == member[k] for k in counters), "membro")
        kib = counters["read_sectors"]/2
        members.append(dict(counters, mean_KiB=kib/counters["read_ops"], MiB_s=kib/1024/dt))
    need(len(members) == 2 and isclose(total["rate_MiB_s"], dose/dt), "velocità")
    need(sum(i["irq"]["storage"] for i in rows) == total["irq"]["storage"], "IRQ check")
    return dict(ref_MiB_s=ref["MiB_s"], U02_MiB_s=dose/dt, dose_MiB=dose, seconds=dt,
                intervals=len(rows), ticks=ticks, busy_ticks_pct=100*busy/sum(ticks),
                busy_wall_pct=busy/dt, cpu_ms_MiB=busy*10/dose, iowait_pct=100*ticks[4]/sum(ticks),
                storage_irqs=total["irq"]["storage"], members=members,
                physical_MiB_s=sum(i["MiB_s"] for i in members))


def delta(row, label):
    def fields(side):
        lines = [l[len(label):] for l in row[side].splitlines() if l.startswith(label + " ")]
        need(len(lines) == 1, label)
        return list(map(int, lines[0].split()))
    before, after = fields("before"), fields("after")
    need(len(before) == len(after), label)
    return [b-a for a, b in zip(before, after)]


def local():
    raw, admitted = phy("v3/feroceon"), phy("v3/feroceon-result")["arms"]
    need(len(raw) == len(admitted) == 6, "RA")
    series = []
    for idx, (row, report) in enumerate(zip(raw, admitted), 1):
        reader, env = row["reader"], report["envelope"]
        need(report["arm"] == idx and reader["ok"] and reader["pre_pages"] == 0
             and reader["verified_B"] == 128*2**20 and reader["post_pages"] == 32768, "freddo")
        ns = reader["last_ns"] - reader["start_ns"]
        steps = sorted(reader["step_ns"])
        need(len(steps) == 128 and sum(steps) == ns == report["elapsed_ns"], "durata")
        ra = {"A": 128, "B": 256}[row["row"].split()[2]]
        need(ra == report["RA_KiB"] and isclose(128e9/ns, report["MiB_s"]), "banda")
        disks = {}
        for name in ("md0", "rd0", "rd1"):
            values = delta(row, "disk " + name)
            disks[name] = {key: values[pos] for key, pos in
                           zip(("reads","merges","sectors","writes","written_sectors"), (0,1,2,4,6))}
            need(all(v == env[name][k] for k, v in disks[name].items()), name)
            need(values[2] == (0 if name == "rd1" else 262144), name)
        ticks = delta(row, "cpu")[:8]
        irq, = delta(row, "irq sata-7042")
        need(irq == env["sata-7042"]["count"], "7042")
        series.append(dict(arm=idx, RA_KiB=ra, MiB_s=128e9/ns, disks=disks, irq7042=irq,
                           concurrent_writes=any(d["writes"] for d in disks.values()),
                           envelope_busy_ms_MiB=(sum(ticks)-ticks[3]-ticks[4])*10/128,
                           reader_ms_MiB=reader["cpu_ns"]/128e6,
                           step_ms={p:steps[ceil(128*p/100)-1]/1e6 for p in (50,95,99,100)}))
    return series


def nfs():
    raw, admitted = phy("v6/samples"), phy("v6/results")
    need(len(raw) == len(admitted) == 6, "NFS")
    series = []
    for idx, (row, report) in enumerate(zip(raw, admitted), 1):
        cl, r = row["client"], report["read"]
        size = cl[3]["profile_kib"]
        need(cl[3]["geometry"]["rsize"] == size*1024 and size == report["profile_kib"], "rsize")
        rpc = cl[9]["operations"]["READ"]
        need(rpc["operations"] == rpc["transmissions"] == 32768//size and not rpc["errors"], "READ")
        delivery = cl[5]["timing"]["delivery_ns"]
        need(len(delivery) == 32 and cl[5]["size"] == 32*2**20 and r["client_sha_matches"]
             and cl[8]["sha256"] == row["read_sha256"] and r["payload_accounted"], "integrità")
        need(isclose(32e9/delivery[-1], r["timing"]["MiB_s"]), "durata")
        series.append(dict(arm=idx, profile_KiB=size, MiB_s=32e9/delivery[-1], reads=rpc["operations"],
                           first_ms=delivery[0]/1e6, max_gap_ms=max(b-a for a,b in zip(delivery,delivery[1:]))/1e6))
    return series


def provenance():
    installation = phy("v7/installation")
    path = "buildroot/full-system/revival-nfs-read-only"
    need(sha256(source(C, path)).hexdigest() == installation["files"]["/usr/sbin/revival-nfs-read-only"], "NFSD")
    need({"md rd0 in_sync", "md rd1 in_sync", "nfs owner read-write",
          "nfs listeners tcp=1 tcp6=0 udp=0 udp6=0 rdma=0 unknown=0"}
         <= set(installation["observed"]), "servizio e membri")
    need(installation["new_boot"] and installation["gpt_same"] and installation["p2_mounted"]
         and {"md read_ahead_kb 128","md rd0 controller 7042","md rd1 controller 7042",
              "md degraded 0","nfs threads 2","nfs versions +3","nfs max_block_size 262144"}
         <= set(installation["observed"]), "avvio")
    return {k:installation[k] for k in ("installed_p1","previous_p1","kernel","modules","fdt","files")}


def recover(qnap):
    for ref, pages in (
        (M, "laboratorio consolidamento-02"),
        (C, "opt-02-phy"),
        (U, "raid1-opt-02"),
        ("4492cceaf94990bcd35adf3f2402469c55fd214c", "raid1-opt-01"),
        ("f0fcb82149fa9647f40286ba0a369ec52c04a9ac", "r-ml-01"),
        ("686bff6aa839bb40ba69fd3c5019d623228f1584", "r-ml-02"),
        ("d3b533ef502f64671da3cd5d55ccc6287745ec86", "sched01 sched01-dipendenze sched01-domanda"),
        (S, "eth06 eth06-f6 sim07 sim07c sim08 mem04 mem04c mem04c-geometria sata-mv phy01 opt02 opt02phy asym01-selezione")):
        for page in pages.split():
            source(ref, W + page + ".md")
    source("29214f170259a58575da8ffac3a038b355db3cd1", "tools/kirkwood-sim/mem01/R1.md")
    refs = {"QNAP-e-Linux.md":"01d53e1e71a6a02d09bb7faf846342e5154d32fb061ec6d60cc8e663b04b8195",
            "Riscontri.md":"a5615751d9790e3a5e6a78784e2d5551d78eb9f5a6d05c878ef4b6d82c298978"}
    vendor = {"storage425.so":"e5cb06760df9bc824e39f7ba4cbcf3e5763b6316061ddc2736ff3bd34c45ada1",
              "fw433/storage433.so":"f4eab99cf8b2dc0f0caeb8831e97f42782bead30a886fe6b48a7c2698353b0f2",
              "fw433/init.d/mountall":"b1bceed056e6cb5cd28b6ea13a7fc9b63ef19fc742278a24c223c2eed241e4c6",
              "fw433/init.d/nfs":"92175dae5b95df433815d44230bcb6e565bdc868d09fc93a28d1e1b73695a3c9"}
    rb = "a6ad46abdab1f648ec9db3efc401415c29efecd6e6207611e38726cbf8930bd2"
    if qnap:
        local_a = qnap.parent / "a"
        for name, digest in vendor.items():
            need(sha256((local_a/name).read_bytes()).hexdigest() == digest, name)
        lines = (local_a/"baseline/drivers/md/raid1.c").read_bytes().splitlines(True)
        need(sha256(b"".join(lines[480:616])).hexdigest() == rb, "read_balance")
        need(b"hdparm -a 8192" in (local_a/"fw433/init.d/mountall").read_bytes().splitlines()[328], "mountall")
        need(b"rpc.nfsd $NO_V3 $NO_V4 8" in (local_a/"fw433/init.d/nfs").read_bytes().splitlines()[283], "NFS")
        for name, digest in refs.items():
            need(sha256((qnap/name).read_bytes()).hexdigest() == digest, name)
    queues = data(S, "phy01/resume-v1/queues")["queue"]
    need(queues["member0"] == queues["member1"], "code PHY")
    eth = data(S, "asym01-selezione/v1/ether")["physical"]
    tx = {}
    for key in ("tx_ge0","tx_ge1","tx_dual"):
        e = eth[key]
        speed = e["dose_MiB"]*1e9/e["body_ns"]
        need(isclose(speed,e["MiB_s"],abs_tol=1e-6), key)
        tx[key] = speed
    return dict(SHA256_git=pins, SHA256_reports_private=refs, SHA256_vendor_private=vendor,
                SHA256_read_balance=rb, boot_v7=provenance(), phy01_96=queues,
                eth06_84a_TX_MiB_s=tx, check=check(), cold_RA02=local(), tmpfs_NFS04=nfs())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--qnap", type=Path, help="consegna privata QNAP con archivio a/ adiacente")
    print(json.dumps(recover(cli.parse_args().qnap), sort_keys=True, indent=2))
