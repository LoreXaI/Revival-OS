#!/usr/bin/env python3
"""Check RC-INT-01 public summary consistency. Raw acquisition still requires report.py."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = {
    "S0": "6e680d830d713737a2c91866f69a73f4d30685bf97ae569b7fb8319680b29d33",
    "S1": "f89c806db4b41391f4c4b6fc2f5999b5081e829f562f270ffff373bd86da30be",
    "X0": "4c170ca46bb3f703644569aa84e773b4564f8dc4d6937580153f4a81c409a43f",
    "X1": "f5fea7acf21ca684376d39872ce6650ad1f8131a3b6968f8acec8b1bb24a3c14",
}
R4 = "65c00ffdad2cb00efa58563571c1eae24d9935d3dbcceafa3640c78368f345fc"
GEOMETRY = {"single-ext4": 1, "raid1-pair": 2, "raid10-4": 4, "raid6-4": 4,
            "raid5-3": 3, "raid5-4": 4, **{f"raid{r}-{n}": n for r in (0, 1) for n in (2, 3, 4)}}


def require(ok, label):
    if not ok:
        raise ValueError(label)


def verify(d):
    require(d["schema"] == "rc-int-01-a3-v2" and d["physical"] is False
            and d["fit_allowed"] is False, "domain")
    require(d["scope"] in {"S1-only", "all"}, "scope")
    profiles = set(ROOT) if d["scope"] == "all" else {"S1"}
    require(set(d["usb"]) == set(d["roots"]) == profiles, "roots")
    require(set(d["md"]["profiles"]) == profiles - {"S0"}, "matrix scope")
    for mode in profiles:
        u = d["usb"][mode]
        require(u["ehci"][mode + ".ext4"] == d["roots"][mode]["root_sha256"] == ROOT[mode], mode)
        require(u["usb_boots"] == u["cron_start_stop"] == 2 and u["state_persistent"], "USB")
        r = u["rescue"]
        require(r["incumbent"] == (ROOT["S0"] if mode.startswith("X") else R4), "rollback pair")
        require(r["full_disk_rollback"] and r["prepare"] and r["invalid_rsa_refused"]
                and r["p1_readbacks"] == 2, "rescue")
    seen = set()
    for profile, data in d["md"]["profiles"].items():
        require(data["guest"] == {"S1": "BASE", "X0": "OFF", "X1": "ON"}[profile], "guest")
        require(data["dma_channels"] == 0 and bool(data["dma_imports"]) == (profile == "X1"), "DMA")
        rows = data["cases"]
        require(len(rows) == 12 and {r["case"]: r["members"] for r in rows} == GEOMETRY, "geometries")
        for r in rows:
            case = r["case"]
            console = r["console_sha256"]
            require(console not in seen and len(console) == 64, "repeated console")
            seen.add(console)
            n = {"raid5-3": 1, "raid5-4": 1, "raid6-4": 2}.get(case, 0)
            k = int(case.startswith(("raid1", "raid5", "raid6"))) + int(n > 0)
            fmt = {"single-ext4": None, "raid1-pair": "1.0"}.get(case, "1.2")
            require(r["metadata"] == fmt and r["reassembled_ro"] == (fmt is not None), case)
            require(r["checks"] == k and r["replacements"] == n and r["e2fsck"] and
                    r["sha_checks"] == 5 + bool(n), case)
            direct, check = r["direct_read_sectors"], r.get("check_read_sectors", {})
            new = r.get("replacement_write_sectors", {})
            require(len(direct) == r["members"] and sum(direct.values()) >= 8192, "direct")
            require(len(check) == (r["members"] if k else 0) and all(v > 0 for v in check.values()), "check")
            require(len(new) == n and all(v >= 8192 for v in new.values()) and
                    set(new) == set(check) - set(direct), "rebuild")
        for metric in ("checks", "sha_checks", "replacements", "e2fsck"):
            require(sum(r[metric] for r in rows) == data[metric], "totals")
    require(d["host"]["public_asset_count"] == 44 and len(d["host"]["browser"]) == 2, "browser")
    for arch in ("arm926", "x86_64"):
        for role, leaks in (("upstream", 16), ("candidate", 0)):
            require(f"tested=96 leaks={leaks} " in d["host"]["tick_zero"][arch + "-" + role], role)
    samples = d["samba"]["samples"]
    require(len(samples) == 3 and {(r["target"], r["provider"]) for r in samples} ==
            {("host", "nettle"), ("host", "host-aesni"), ("arm926", "nettle")}, "providers")
    for sample in samples:
        require(sample["differentials"] == "30" and sample["peer_verified_B"] == "8388688"
                and sample["batch_B"] == "122880", "replay")
    return len(seen)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("report", type=Path)
    args = cli.parse_args()
    raw = args.report.read_bytes()
    print("PASS", verify(json.loads(raw)), "MD cases, report SHA256", hashlib.sha256(raw).hexdigest())
