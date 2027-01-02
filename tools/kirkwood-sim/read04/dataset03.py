# SPDX-License-Identifier: GPL-3.0-or-later
"""Import the 14 physical READ-03B-C doses from the pinned candidate into v1."""
import argparse
import json
import subprocess
from pathlib import Path

from dataset import Campaign, validate
from .first import LOCAL, M, PINS, profile, require, sha

ROOT = Path(__file__).resolve().parents[1]
REV = "57ddd1e936bdc7f8054deec28b848eaaf5d40a73"
SOURCE = REV + ":wiki/docs/testing/evidence/" + LOCAL
P1 = "67d1d758be6438b27b4cd1c7557769adea70c3e721fdeed8bbe7e27ac8203bfa"


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def read():
    raw = git("show", SOURCE)
    require(sha(raw) == PINS[LOCAL], "physical-v1/local.json")
    return json.loads(raw)


def windows(row):
    require(row["request_KiB"] == 128, "dose")
    return delivery_windows(row)


def delivery_windows(row):
    """Two application windows for a 264 MiB transfer at any request size."""
    end = row["elapsed_ns"]
    first = round(row["first_ms"] * 1e6)
    require(row["MiB"] == 264 and 0 < first < end, "delivery")
    times = {key: round(row[key+"_ms"]*1e6) for key in ("p50", "p95", "p99", "p100")}
    return [
        dict(window_id="first", start_ns=0, end_ns=first, denominators=dict(useful_bytes=M),
             sample_counts=dict(step=1), metrics=dict(step_ns=first, throughput_Bps=M*1e9/first),
             flags=["first_mib", "aggregate"]),
        dict(window_id="rest", start_ns=first, end_ns=end, denominators=dict(useful_bytes=263*M),
             sample_counts=dict(step=263), percentile_method="nearest_rank",
             metrics=dict(step_p50_ns=times["p50"], step_p95_ns=times["p95"],
                          step_p99_ns=times["p99"], step_max_ns=times["p100"],
                          throughput_Bps=263*M*1e9/(end-first)),
             flags=["after_first_mib", "aggregate"])]


def build(lots):
    campaign = Campaign()
    for lot in lots:
        for i, row in enumerate(lot["rows"], 1):
            # Preserve lot, ordinal and source. These observations are not paired trials.
            assumptions = dict(source=SOURCE, source_sha256=PINS[LOCAL], window=f'{lot["lot"]}/{i}',
                               position=i, lot_size=len(lot["rows"]), p1=P1,
                               purpose="development_diagnostic", fit_allowed=False,
                               validation_allowed=False, cpu_scope="reader_process",
                               reader_sha256=lot["raw_sha256"][f"reader-{i}-cold.json"])
            campaign.add(
                dict(family_id="read03-local", workload="local-cold-264MiB",
                     hardware_revision="TS-419P+ 88F6282", topology=dict(cores=1, fs="ext4", md="RAID1"),
                     offered_load=dict(file_bytes=5120*M, offset_bytes=1024*M, request_bytes=M//8,
                                       useful_bytes=264*M), arrival_model="synchronous_buffered_read"),
                dict(driver_stage="H3-03B-C", md_profile=profile(row),
                     instrumentation=dict(md_kib=row["md_KiB"], ra_mode=row["mode"])),
                dict(source_kind="physical", session_id="read03-local-rc2-01", split="train",
                     replica=i-1, status="success", coverage_ns=row["elapsed_ns"],
                     formula_version="read04-first-v1", assumptions=assumptions),
                windows(row), [dict(censored=False, progress=True, useful_bytes=264*M,
                                    cpu_ns=round(row["read_cpu_ms_MiB"]*264*1e6))])
    plan = campaign.freeze()
    require(len(plan) == 14 and set(plan.values()) == {"train"}, "one development group")
    return campaign


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path, help="new directory outside the checkout")
    args = parser.parse_args()
    campaign = build(read())
    scripts = ["read04/dataset03.py", "read04/first.py"]
    revision = git("log", "-1", "--format=%H", "--", *scripts).decode().strip()
    dirty = bool(git("status", "--porcelain", "--", *scripts, "dataset", "schemas/v1.json"))
    sources = [{"path": SOURCE, "sha256": PINS[LOCAL]}] + [
        dict(path=f"tools/kirkwood-sim/{name}", sha256=sha((ROOT/name).read_bytes()))
        for name in scripts]
    args.out.mkdir()
    manifest = campaign.write(args.out, git_sha=revision or git("rev-parse","HEAD").decode().strip(),
                              dirty=dirty, source_refs=sources, license="GPL-3.0-or-later")
    require(validate(args.out) == manifest, "v1 round trip")
    print(manifest["dataset_id"], manifest["split_hash"])


if __name__ == "__main__":
    main()
