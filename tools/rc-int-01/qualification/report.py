"""Reconcile the archived RC-INT-01 A3 logs and all three MD matrices, omitting raw consoles."""
import argparse
import csv
import json
from pathlib import Path
import runpy
import subprocess as sp

from roots import HISTORICAL, require, sha

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
SYSTEM = REPO / "buildroot/full-system"
PROFILES = {"S1": "BASE", "X0": "OFF", "X1": "ON"}
ORIGIN = "69f765eca8aa67ee07dc12d0590006484b780ba4"
SMB = "c881c5917c340ec94b3b7ee0dcdef8bb3c8adb17"


def read(path):
    return json.loads(path.read_text())


def check_manifest(folder, file):
    sp.run(["sha256sum", "--status", "-c", file], cwd=folder, check=True)


def manifest(path):
    pairs = [line.split() for line in path.read_text().splitlines()]
    result = {name: digest for digest, name in pairs}
    require(len(pairs) == len(result), path)
    return result


def guest_profiles(private, adapter, roots, profiles):
    # The pinned verifier checks each console, the recorded geometry,
    # member deltas, read and rebuild traffic, digests and clean closure.
    check_manifest(adapter, "files.sha256")
    helpers = runpy.run_path(str(adapter / "summary.py"))
    historical = helpers["HISTORICAL"]
    with historical.open() as f:
        baseline = {r["case"]: r for r in csv.DictReader(f, delimiter="\t")}
    require(len(baseline) == 12, "matrix")
    receipt = {"source": ORIGIN, "historical_sha256": sha(historical),
               "adapter": manifest(adapter / "files.sha256"), "profiles": {}}
    fixtures = helpers["fixture_hashes"]()
    for profile, mode in profiles.items():
        folder = private / "build" / mode
        check_manifest(folder, "SHA256SUMS")
        check_manifest(folder / "modroot/lib/modules", "modules.sha256")
        cfg = (folder / "kernel/.config").read_text().splitlines()
        common = dict(inputs=manifest(folder / "inputs.sha256"), sources=manifest(folder / "source.sha256"))
        expected = {"dma_find_channel", "dmaengine_get", "dmaengine_put"}
        imports = set((folder / "async-imports.txt").read_text().splitlines()) & expected
        require(imports == (expected if mode == "ON" else set()), "async import")
        if mode == "BASE":
            require("# CONFIG_DMADEVICES is not set" in cfg, "BASE")
            require(not (folder / "delta.txt").read_text(), "baseline config changed")
            receipt.update(common)
        else:
            require(common.items() <= receipt.items(), "source or compiler mismatch")
            option = "CONFIG_ASYNC_TX_DMA=y" if mode == "ON" else "# CONFIG_ASYNC_TX_DMA is not set"
            cfg.remove(option)
            if mode == "OFF":
                control = cfg
            else:
                require(control == cfg, "additional Kconfig drift")
        cases = []
        for name, reference in baseline.items():
            summary, identity = helpers["verify"](folder, name, reference)
            require(fixtures.items() <= identity.items() and identity["root_sha256"] == roots[profile]
                    and identity["dtb_sha256"] == sha_dtb(private), "MD fixture identity")
            cases.append(summary)
        receipt["profiles"][profile] = dict(
            guest=mode, module_manifest=manifest(folder / "modroot/lib/modules/modules.sha256"),
            config_delta=(folder / "delta.txt").read_text().splitlines(),
            build=manifest(folder / "SHA256SUMS"), dma_imports=sorted(imports),
            zImage_bytes=(folder / "kernel/arch/arm/boot/zImage").stat().st_size,
            dma_channels=0, cases=cases, e2fsck=sum(row["e2fsck"] for row in cases),
            replacements=sum(row["replacements"] for row in cases),
            checks=sum(row["checks"] for row in cases), sha_checks=sum(row["sha_checks"] for row in cases))
    receipt["fixture_sha256"] = fixtures
    return receipt


def sha_dtb(private):
    return read(private / "ehci-S1/receipt.json")["versatile-pb.dtb"]


def usb(private, adapter, roots):
    evidence = {}
    for profile, digest in roots.items():
        d = private / ("ehci-" + profile)
        receipt = read(d / "receipt.json")
        for path in [HERE / "ehci.py", SYSTEM / "test-release-qemu.py", d / "first.log", d / "reboot.log"]:
            require(sha(path) == receipt[path.name], str(path))
        require(receipt[profile + ".ext4"] == digest, profile)
        if profile == "S1":
            require(sha(HERE / "samba_service.py") == receipt["samba_service.py"], "S1 service")
        for phase in ("first", "reboot"):
            text = (d / (phase + ".log")).read_text()
            for item in ("Starting crond: OK", "Stopping crond: stopped", "Restarting system"):
                require(item in text, f"{profile} {phase} {item}")
        item = {"ehci": receipt, "state_persistent": True, "usb_boots": 2, "cron_start_stop": 2}
        if (private / "rescue" / profile).exists():
            d = private / "rescue" / profile
            previous = HISTORICAL if profile in ("S0", "S1") else roots["S0"]
            require(manifest(d / "SHA256SUMS") == {"incumbent.ext4": previous, "candidate.ext4": digest},
                    "SWU input mismatch")
            proofs = manifest(d / "inputs.sha256")
            for path in [d / "console.log", d / "verdict.log", d / "rescue-r4.py", adapter / "rescue-r4.patch",
                         SYSTEM / "test-usb-release-rescue-qemu.py"]:
                require(proofs[path.name] == sha(path), "rescue runner")
            verdict = (d / "verdict.log").read_text()
            require("PASS exact release images installed and rolled back" in verdict
                    and "PASS SWUpdate prepare and authenticated Samba format" in verdict, "rescue")
            text = (d / "console.log").read_text()
            for key, n in {"RSA signature failed": 1, "PASS p1 readback": 2, "REVIVAL_SAMBA_FORMATS 2 2": 2,
                           f"REVIVAL_IMAGES 6.12.119 {digest} {previous}": 4}.items():
                require(text.count(key) == n, f"SWU {profile} {key}")
            item["rescue"] = dict(incumbent=previous, prepare=True, invalid_rsa_refused=True,
                                  full_disk_rollback=True, p1_readbacks=2, evidence=proofs)
        else:
            raise ValueError(f"{profile} missing rescue")
        evidence[profile] = item
    return evidence


def reviewed_logs(folder, sources, count):
    results = {}
    for line in (folder / "receipts").read_text().splitlines():
        name, script_hash, log_hash = line.split()
        log = folder / (Path(name).name + ".log")
        require(sha(sources / name) == script_hash and sha(log) == log_hash, name)
        require("PASS " in log.read_text(), name)
        results[name] = dict(script=script_hash, log=log_hash)
    require(len(results) == count, str(folder))
    return results


def host_evidence(private, archive):
    md = archive / "md"
    check_manifest(md, "SHA256SUMS")
    zero = {}
    for arch in ("arm926", "x86_64"):
        for role, expected in (("upstream", 16), ("candidate", 0)):
            case = arch + "-" + role
            text = (md / case / "summary.txt").read_text().strip()
            require(f"tested=96 leaks={expected} sticky_after_another_bio={expected} " in text, case)
            zero[case] = text
    scope = (md / "scope.log").read_text().strip()
    require("500000 decisions, 265502 busy, 166633 bypasses; 14 fallbacks" in scope, "scope")
    storage = {}
    for name in ("observation.log", "protection-asan.log"):
        log = archive / "storage" / name
        require(log.read_text().startswith("PASS "), name)
        storage[name] = sha(log)
    recovery = archive / "recovery"
    recovery_hashes = manifest(recovery / "inputs.sha256")
    for item in ("interrupt", "thermal-delay"):
        verdict = recovery / (item + ".verdict")
        require("PASS cold recovery and clean remount" in verdict.read_text(), item)
        for file in (verdict, recovery / (item + ".log")):
            require(sha(file) == recovery_hashes[file.name], item)
    check_manifest(private / "ui/public", private / "browser/assets.sha256")
    assets = manifest(private / "browser/assets.sha256")
    require(len(assets) == 44, "assets")
    return dict(host=reviewed_logs(archive / "host", SYSTEM, 8), storage=storage,
                browser=reviewed_logs(private / "browser", REPO / "ui/phase4", 2),
                public_asset_count=len(assets), public_assets_sha256=sha(private / "browser/assets.sha256"),
                boot_recovery=recovery_hashes, tick_zero=zero, md_scope=scope,
                md_evidence=manifest(md / "SHA256SUMS"), md_sources_sha256=sha(md / "sources.sha256"))


def samba_evidence(private):
    folder = private / "samba"
    replay = folder / "replay"
    check_manifest(replay, "results.sha256")
    check_manifest(folder, "scripts.sha256")
    sp.run(["python3", "-B", folder / "tools/smb-s1/check.py", replay],
           check=True, stdout=sp.DEVNULL)
    require("PASS five files" in (folder / "image.log").read_text(), "S1 overlay")
    with (replay / "checks.csv").open() as stream:
        samples = list(csv.DictReader(stream))
    require(len(samples) == 3, "provider coverage")
    return dict(replay_source=SMB, acquisition=manifest(replay / "results.sha256"),
                suite=manifest(folder / "scripts.sha256"), samples=samples,
                image_review=sha(folder / "image.log"), overlay=manifest(replay / "overlay.sha256"))


def report(archive, core):
    private = archive / "final"
    adapter = private / "adapter/tools/async-tx-dma/md"
    records = read(private / "roots.json")
    require(set(records) == {"S0", "S1", "X0", "X1"}, "root profiles")
    if core:
        records = {"S1": records["S1"]}
    profiles = {"S1": PROFILES["S1"]} if core else PROFILES
    roots = {p:r["root_sha256"] for p,r in records.items()}
    return dict(schema="rc-int-01-a3-v2", scope="S1-only" if core else "all", physical=False, fit_allowed=False,
                roots=records, usb=usb(private, adapter, roots), host=host_evidence(private, archive),
                samba=samba_evidence(private), md=guest_profiles(private, adapter, roots, profiles),
                scripts={p.name:sha(p) for p in sorted(HERE.iterdir()) if p.suffix in {".sh", ".py"}})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("archive", type=Path)
    cli.add_argument("--core", action="store_true", help="S1 guest only, no claim on X0/X1 or S0 rollbacks")
    args = cli.parse_args()
    print(json.dumps(report(args.archive.resolve(), args.core), indent=2, sort_keys=True))
