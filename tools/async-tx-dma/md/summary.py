"""Cross-check parity outcomes, disk geometry and immutable inputs independently of the runner."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess as sp

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
HISTORICAL = REPO / "docs/evidence/v1.91-rc1/storage-concurrency-data/arm926-6.12.119.tsv"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def manifest(path):
    return {p: d for d,p in (s.split() for s in path.read_text().splitlines())}


def between(row, prefix, field):
    counters = row["counters"]
    before, after = [counters[prefix + suffix] for suffix in ("_before", "_after")]
    require(before.keys() == after.keys(), "counter membership changed")
    deltas = {key: pair[field] - before[key][field] for key, pair in after.items()}
    require(min(deltas.values()) >= 0, "counter regression")
    return {k:v for k,v in deltas.items() if k != "md0"}


def verify(directory, name, reference):
    row = json.loads((directory / (name + ".json")).read_text())
    require(row["case"] == name and row["profile"] == directory.name, "case")
    require(row["metadata"] == (None if reference["metadata"] == "-" else reference["metadata"])
            and row["disks"] == int(reference["disks"])
            and row["reassembled_ro"] == bool(int(reference["reassembly_ro"])), "matrix geometry")
    require(row["clean_exit"] and row["dma_channels"] == 0 and row["e2fsck"], "closure")
    require(row["runner_sha256"] == sha(HERE / "matrix.py")
            and row["log_sha256"] == sha(directory / (name + ".log"))
            and row["kernel_sha256"] == sha(directory / "kernel/arch/arm/boot/zImage")
            and row["modules_manifest_sha256"] == sha(directory / "modroot/lib/modules/modules.sha256"),
            "acquisition drift")
    parity = {"raid5-3":1, "raid5-4":1, "raid6-4":2}.get(name, 0)
    require(row["sha_checks"] == 5 + bool(parity) and row["recovery_new_members"] == parity
            and row["checks"] == int(reference["checks"]) + bool(parity), "check counts")
    direct = between(row, "direct", 0)
    require(sum(direct.values()) >= 8192 and len(direct) == row["disks"], "direct traffic")
    outcome = dict(case=name, metadata=row["metadata"], members=row["disks"], sha_checks=row["sha_checks"],
                   e2fsck=row["e2fsck"], reassembled_ro=row["reassembled_ro"], checks=row["checks"],
                   replacements=parity, direct_read_sectors=direct, console_sha256=row["log_sha256"])
    if row["checks"]:
        reads = between(row, "check", 0)
        require(len(reads) == row["disks"] and all(reads.values()), "member check not observed")
        outcome["check_read_sectors"] = reads
    if parity:
        writes = between(row, "new", 1)
        require(len(writes) == parity and min(writes.values()) >= 8192, "replacement coverage")
        require(set(writes) == set(reads) - set(direct), "new members missing")
        outcome["replacement_write_sectors"] = writes
    consensus = {k: row[k] for k in ("file_sha256", "raw_full_sha256", "raw_partial_sha256",
                                     "root_sha256", "dtb_sha256")}
    require(len(set(consensus.values())) == len(consensus), "fixture alias")
    return outcome, consensus


def summarize(args):
    with HISTORICAL.open() as f:
        baseline = {r["case"]:r for r in csv.DictReader(f, delimiter="\t")}
    require(len(baseline) == 12, "matrix")
    shared = None
    profiles = {}
    for mode in ("OFF","ON"):
        folder = args.build / mode
        sp.run(["sha256sum", "--status", "-c", "SHA256SUMS"], cwd=folder, check=True)
        sp.run(["sha256sum", "--status", "-c", "modules.sha256"],
               cwd=folder / "modroot/lib/modules", check=True)
        cfg = (folder / "kernel/.config").read_text().splitlines()
        option = "CONFIG_ASYNC_TX_DMA=y" if mode == "ON" else "# CONFIG_ASYNC_TX_DMA is not set"
        require(option in cfg, "profile")
        cfg.remove(option)
        common = dict(config=cfg, source=manifest(folder/"source.sha256"), tools=manifest(folder/"inputs.sha256"))
        if mode == "OFF":
            first = common
        else:
            require(first == common, "unexpected profile differences")
        receipts = []
        for name, reference in baseline.items():
            summary, identity = verify(folder, name, reference)
            if shared is None:
                shared = identity
            require(identity == shared, "fixture changed")
            receipts.append(summary)
        imports = set((folder/"async-imports.txt").read_text().splitlines())
        expected = {"dma_find_channel", "dmaengine_get", "dmaengine_put"}
        require(imports & expected == (expected if mode == "ON" else set()), "channel import")
        profiles[mode] = dict(cases=receipts, build=manifest(folder/"SHA256SUMS"),
                              channel_imports=sorted(expected & imports),
                              modules=manifest(folder/"modroot/lib/modules/modules.sha256"),
                              config_changes_from_guest=(folder/"delta.txt").read_text().splitlines())
    rescue = args.build / "rescue"
    return dict(schema="xor-guest-v1", hardware_observed=False, calibration=False,
                scope="ARM926 VersatilePB software path, DMA class empty, 24 independent boots",
                geometry_control_sha256=sha(HISTORICAL), identities=shared, profiles=profiles,
                sources=common["source"], tools=common["tools"],
                scripts={p.name:sha(p) for p in sorted(HERE.iterdir()) if p.suffix in (".py",".sh")},
                rescue=manifest(rescue/"inputs.sha256") if (rescue/"inputs.sha256").exists() else None)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("build", type=Path)
    print(json.dumps(summarize(cli.parse_args()), indent=2, sort_keys=True))
