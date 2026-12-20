"""Reconcile the private r5 run. Emit only aggregate, shareable evidence."""
import argparse
import csv
import json
from pathlib import Path
import runpy
import subprocess as sp
import sys

from report import (HERE, REPO, SYSTEM, check_manifest, guest_profiles,
                    manifest, read, reviewed_logs)
from roots import require, sha, verify

KERNEL = HERE.parent / "kernel"
ROOT = HERE.parent / "root"
S0 = "f35602483a5360ba38b09661183f7a4dd1b6b21a3b4133827628c6d3233998c2"
S1 = "6312a8a4bc722ce571069265bd9421e6bc6faec09405e3604b6743a8c306bcee"


def capture(*args):
    return sp.check_output([sys.executable, "-B", *args], text=True)


def reconcile(lab, run, guest, replica, samba, qk):
    previous = lab / "rc-int-01-v2/a"
    rev2, = manifest(ROOT / "s1-rev2.sha256").values()
    roots = run / "roots"
    for folder in roots, replica:
        check_manifest(folder, "SHA256SUMS")
    require((roots / "SHA256SUMS").read_bytes() == (replica / "SHA256SUMS").read_bytes(), "root repeat")
    images = verify(lab / "r4-root-md/candidate.ext4", roots, {"S0": S0, "S1": S1},
                    samba / "replay/overlay")
    require([images[p]["declared_changes"] for p in ("S0", "S1")] == [21, 26], "unexpected delta")
    for profile, image_dir, key in (("R0", roots, S1), ("H3", roots, S1),
                                    ("H3", previous / "roots-v2", rev2)):
        base = previous if profile == "R0" else run
        proof = json.loads(capture(KERNEL / "check.py", base / "kernel", image_dir, profile, "S1", key))
        require(proof["files"] == 63, "module set")
    faults = json.loads(capture(KERNEL / "negative.py", run / "kernel/H3"))
    require(len(faults) == 5, "boot cases")
    target = read(run / "kernel/H3/receipt.json")
    reference = read(previous / "kernel/R0/receipt.json")
    for field in ("dtb_sha256", "rootfs1", "md", "index", "config", "exports", "release"):
        require(target[field] == reference[field], "r5 drift " + field)
    eth = read(run / "eth-reg2/summary.json")
    rx = read(run / "h3.json")
    require(len(eth["transitions_patch_count"]) == 25 and eth["irq"]["H3"]["zero_keeps_retry"] == 1
            and eth["irq"]["H3"]["orion_sha256"] == eth["irq"]["R0"]["orion_sha256"], "IRQ")
    retry = rx["retry"]
    require(retry["driver_sha256"] == target["ethernet"] == rx["guard_replay"]["driver_sha256"]
            and retry["maps"] == retry["unmaps"] == 649 and retry["rejected_lengths"] == 6
            and retry["timer_fires"] == 15 and not rx["guard_replay"]["residual_maps"], "H3")

    host = reviewed_logs(run / "host", SYSTEM, 8)
    ui = reviewed_logs(run / "browser-sync", REPO / "ui/phase4", 2)
    assets = run / "browser-sync/assets.sha256"
    check_manifest(run / "ui/public", assets)
    require(sha(assets) == sha(previous / "qualification/final/browser/assets.sha256"), "UI asset drift")
    check_manifest(REPO, run / "media/sources.sha256")
    check_manifest(run / "media", "logs.sha256")
    for record in manifest(run / "media/logs.sha256"):
        require("PASS " in (run / "media" / record).read_text(), record)
    for case in ("interrupt", "thermal-delay"):
        require("PASS cold recovery and clean remount" in
                (run / "recovery2" / (case + ".verdict")).read_text(), case)
    require("PASS ARM926 BusyBox init" in (run / "launch-arm2.log").read_text(), "launch")

    for name, image, key in (("ehci-base", "S0", S0), ("ehci-s1", "S1", S1)):
        folder = run / name
        boot = read(folder / "receipt.json")
        require(boot[image + ".ext4"] == key and boot["ehci.py"] == sha(HERE / "ehci.py"), name)
        for log in ("first.log", "reboot.log"):
            require(sha(folder / log) == boot[log] and (folder / log).stat().st_size, log)
    require(boot["samba_service.py"] == sha(HERE / "samba_service.py")
            and boot == read(guest / "ehci-S1/receipt.json"), "guest selector")
    capture(ROOT / "test-rev2.py", lab, "--guest", guest, S1)
    for name, old, new in (("forward", rev2, S1), ("reverse", S1, rev2)):
        plan = run / "usb" / name / "plan.json"
        require(read(plan)["images"] == {"rollback": old, "candidate": new}
                and name + " " + sha(plan) in (run / "usb.log").read_text().splitlines(), name)

    independent = run / "exchange/B-S1-OFFLINE-01"
    check_manifest(independent, "manifest")
    check_manifest(samba / "replay", "results.sha256")
    evidence = manifest(independent / "results.sha256")
    require(len(evidence) == 13 and evidence == manifest(samba / "replay/results.sha256"), "B disagreement")
    require("PASS five files" in (samba / "image.log").read_text(), "S1 packaging")
    with (samba / "replay/accept-errors.csv").open() as f:
        failures = [(x["accept"], x["send"], x["result"]) for x in csv.DictReader(f)]
    require(failures == [("1", "0", "decline"), ("2", "1", "discard")], "fallback")
    bridge = runpy.run_path(str(ROOT / "qk-report.py"))["inspect"](qk, S1)
    require(bridge == read(run / "qk.json"), "QK mismatch")
    md = guest_profiles(guest, guest / "adapter/tools/async-tx-dma/md",
                        {"S1": S1}, {"S1": "BASE"})["profiles"]["S1"]
    return dict(scope="r5 offline", physical=False, fit_allowed=False, default="S0",
                p1={"S0": S0, "S1": S1, "rollback": rev2},
                kernel={key: target[key] for key in ("profile", "zimage", "config", "notes", "ethernet",
                                                    "exports", "prefix_margin", "wrapper_bytes", "md")},
                boot_negative=sorted(faults), host_suites=sorted(host), ui_suites=sorted(ui),
                assets_sha256=sha(assets), ehci_boots=4, swupdate="rev2 to r5 to rev2",
                rx=retry, irq_rows=eth["irq"]["H3"]["rows"], samba_replay_files=len(evidence),
                fallback=failures, storage={k: md[k] for k in ("e2fsck", "replacements", "checks", "sha_checks")},
                geometries=[c["case"] for c in md["cases"]],
                qk=[r["simulation"]["completed"] for r in bridge["runs"]])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("lab", "run", "guest", "replica", "samba", "qk"):
        parser.add_argument(name, type=lambda s: Path(s).resolve(strict=True))
    print(json.dumps(reconcile(**vars(parser.parse_args())), indent=2, sort_keys=True))
