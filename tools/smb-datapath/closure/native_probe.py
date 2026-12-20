#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Standalone synthetic TX on physical r4, additive diagnostic-only SIM-06."""
from pathlib import Path
import argparse
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
NATIVE = HERE.parent / "backend-close/native"
sys.path.insert(0, str(HERE.parent / "qualification-8m"))
import exchange as x
sys.path.pop(0)

BATCH = "closure-native-probe"
PROBE = "a468865bae611936af866fb0f206cc5d8bcfe2103cb7a2b1e24e752ec62009eb"
NETTLE = "1daa3b8a7dc50a3f2ccb391d99de44c898f4b5eef7b65a4f7a20579868e180f8"
CHECKER = "afb9906343cb70c9db11b8e420f0902d265d7b7f68e8921fa34bd5fef20d0bee"
BASE = "8429622bd169f57bba00a3f72dbdb15e30fde9d7"
LENGTHS = {"kat":32, "edge":131073, "full":8388688}
METRICS = ("cbc_sndbuf cbc_rcvbuf ecb_sndbuf ecb_rcvbuf bind_errno budget_errno tx_errno "
           "sealed bytes_ok tag_ok sha256_ok cbc ecb cbc_B ecb_B max_B first_cbc_B first_ecb_B "
           "last_cbc_B last_ecb_B setup budget_calls accept send recv close heap_wipe_B gather_B "
           "inplace_B tx_user_us tx_system_us start_ns end_ns wall_ns thread_cpu_ns "
           "verify_wall_ns verify_cpu_ns tx_minflt tx_majflt peak_pre_kib peak_post_kib").split()


def digest(path):
    return x.sha(path.read_bytes())


def observation(i, kib, stage, raw, exited_ok):
    x.require(kib in (32,120) and stage in LENGTHS, "case")
    row = dict(session_id=BATCH, run_id=f"r{i}", window_id="w1",
               pair_id=None, order=i, stage=stage, batch_bytes=kib*1024,
               planned_message_bytes=LENGTHS[stage], source_row_sha256=x.sha(raw),
               provider_requested="afalg", provider_evidence="unknown",
               status="interrupted", integrity=None, read_max_bytes=None, smb_bytes=None,
               smb_verified_bytes=None, nfs_offer_Bps=None, nfs_bytes=None,
               probe="standalone_synthetic", md_state=None, missing_reason={"md_state":"cleanup_only"})
    for key in ("pair_id","read_max_bytes","smb_bytes","smb_verified_bytes",
                "nfs_offer_Bps","nfs_bytes","negotiated_read_bytes","read_actual_bytes",
                "gnutls_thread_cpu_ns","worker_cpu_ns","worker","smb_max_pause_ns"):
        row["missing_reason"][key] = "not_a_service_transfer"
    checker = NATIVE / "check-probe.py"
    x.require(digest(checker) == CHECKER, "checker revision")
    if not exited_ok:
        row.update(stop_reason="probe_interrupted", probe_verified=False)
        row["missing_reason"]["integrity"] = "incomplete"
        return x.complete(row)
    check = subprocess.run([sys.executable, "-B", str(checker), "marvell", str(kib), stage],
                           input=raw, capture_output=True, timeout=5)
    x.require(check.returncode == 0, "claimed success failed revalidation")
    r = x.decode(raw)
    x.require(all(x.uint(r[k]) for k in METRICS), "counter types")
    row.update(status="success", integrity=True, probe_verified=True, provider="cesa",
               provider_evidence="named_skcipher_complete", cesa_ops=1, fallback_ops=0,
               start_ns=r["start_ns"], end_ns=r["end_ns"], coverage_ns=r["wall_ns"],
               explicit_copy_bytes=r["gather_B"],
               tx_message_bytes_histogram={str(r["message_B"]):1},
               probe_measurement={k:r[k] for k in METRICS},
               provider_drivers=[r["bound_cbc"],r["bound_ecb"]])
    row["missing_reason"]["scratch_peak_bytes"] = "heap_only_recorded"
    return x.complete(row)


def export(source, folder):
    from reduce import PROOFS
    cleanup = x.read(source / "cleanup.json")
    x.require(all(cleanup[k] is True for k in (
        "verified", "isolated", "original_runtime", "production_listener_unchanged",
        "production_accounts_untouched", "removed_files", "removed_private_passdb"))
        and cleanup["md"] == "idle", "scope still open")
    proof = x.read(source / "native-provenance.json")
    x.require(proof["synthetic"] is True and proof["listener_clients"] == 0 and
              proof["checker"] == CHECKER and proof["arm"] == PROBE and
              proof["runner"] == "42a7a7418bffa90654e4b4b7291ed9b8a17ccb9669d61ffbbc28aaec99bf8ac2",
              "provenance")
    plan = [dict(stage=s, kib=b, arm_sha256=PROBE, provider="marvell", tx="native")
            for s in LENGTHS for b in (32,120)]
    run = x.read(source / "run.json")
    x.require(run["preflight_proofs"] == PROOFS and run["plan"] == plan, "plan or baseline")
    sources = {k:digest(source / k) for k in ("native-provenance.json","run.json","cleanup.json")}
    sources.update({f"preflight-{i}":v for i,v in enumerate(PROOFS,1)})
    sources.update(checker=CHECKER, runner=proof["runner"], probe_arm=PROBE,
                   reducer=digest(Path(__file__)), exchange=digest(Path(x.__file__)),
                   archive_nettle=NETTLE)
    # Archived r4 module hashes are not a new inspection of in-memory drivers.
    baseline = HERE.parents[2] / "docs/evidence/v1.91-rc1/tools/smb-datapath/provider/check-c2.sh"
    for line in baseline.read_text().splitlines():
        if re.fullmatch(r"[a-f0-9]{64}  [\w./-]+", line):
            value, pathname = line.split()
            sources["archive-" + Path(pathname).name] = value
    x.require(sources["archive-notes"] == x.KERNEL and "archive-marvell-cesa.ko" in sources,
              "archive provenance")
    for name in ("probe.c","tx.c","tx.h","extract.py","build-probe.sh"):
        sources[name] = digest(NATIVE / name)

    cases = sorted(source.glob("case-*"))
    x.require(0 < len(cases) <= len(plan), "attempt count")
    rows = []
    prior_tx = prior_attempt = 0
    for i, case in enumerate(cases,1):
        x.require(case.name == f"case-{i:02}" and x.read(case/"case.json") == plan[i-1],
                  "attempt order")
        for name in ("case.json","attempt.json","native.json"):
            if (case/name).is_file():
                sources[f"r{i}-{name}"] = digest(case/name)
        a = x.read(case/"attempt.json") if (case/"attempt.json").is_file() else {}
        raw = (case/"native.json").read_bytes() if (case/"native.json").is_file() else b""
        ok = a.get("status") == "verified"
        row = observation(i, plan[i-1]["kib"], plan[i-1]["stage"], raw, ok)
        if ok:
            x.require(row["start_ns"] > prior_tx, "NAS monotonic order")
            prior_tx = row["end_ns"]
        if ok or ("begin_ns" in a and "end_ns" in a):
            x.require(x.uint(a["begin_ns"]) and x.uint(a["end_ns"]) and
                      prior_attempt < a["begin_ns"] < a["end_ns"], "client attempt timing")
            row.update(attempt_begin_ns=a["begin_ns"],attempt_end_ns=a["end_ns"])
            prior_attempt = a["end_ns"]
        rows.append(row)
    windows = b"".join(map(x.encode, rows))
    manifest = x.metadata(BATCH, rows, sources, windows, b"")
    manifest.update(source_base=BASE, timing_eligible=False, diagnostic=True,
                    standalone_synthetic=True, plan_count=len(plan),
                    interrupted=sum(row["status"]!="success" for row in rows),
                    unstarted=len(plan)-len(rows), paired=False,
                    clock={"app":"nas-monotonic","attempt":"client-monotonic"},
                    config={k:v for k,v in x.CONFIG.items() if k not in ("dialect","signing_required")},
                    cleanup_md_state="idle", probes="standalone TX and first socket budgets",
                    uncertainty="single sample per case, no clock alignment, no SMB transfer",
                    attribution="completed named skciphers, cesa_ops counts verified CCM messages",
                    archive_scope="prior r4 C2 image, no new module or library hash on target")
    manifest["units"].update(tx_user_us="us", tx_system_us="us")
    folder.mkdir(mode=0o700,parents=True,exist_ok=False)
    (folder/"windows.jsonl").write_bytes(windows)
    (folder/"tcp.jsonl").write_bytes(b"")
    (folder/"manifest.json").write_bytes(x.encode(manifest))
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("folder",type=Path)
    args = parser.parse_args()
    result = export(args.source, args.folder)
    print(result["records"], "attempts", result["interrupted"], "interrupted",
          result["unstarted"], "unstarted", digest(args.folder / "manifest.json"))
