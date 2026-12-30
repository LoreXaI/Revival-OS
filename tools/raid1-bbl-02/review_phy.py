"""Cross-check the public BBL-02-PHY offline record, without accessing hardware."""
import hashlib
import json
from pathlib import Path
import sys

from archive import require


def verify(root):
    def read(name):
        return json.loads((root / (name + ".json")).read_bytes())

    evidence = read("manifest")
    for name, digest in evidence["files"].items():
        require(Path(name).name == name and name.endswith(".json"), "file name")
        require(hashlib.sha256((root / name).read_bytes()).hexdigest() == digest, name)
    freeze = read("freeze-v2")
    old = "2dbe2c52c5c21eb3ade86d76ad8b437a37fbd554ca72ee1824c2f8e4efd19a40"
    new = freeze["p1_sha256"]
    require(evidence["reference"] == read_parent(root)["p1"] != new != old, "replica")
    for direction, pair in [("forward", [old, new]), ("inverse", [new, old])]:
        test = read(direction)
        require(freeze["rehearsal_sha256"][direction] == evidence["files"][direction + ".json"], direction)
        require(test["offline"] and not test["signed_for_device"] and
                [test["initial_final_p1"], test["variant_p1"]] == pair and
                test["verified_writes"] == test["rejected_mounted_p2"] == 2 and
                test["rejected_ed25519"] == 1, "rescue")
    g13 = read("g13-v2")
    require(g13["p1"] == new and freeze["g13_sha256"] == evidence["files"]["g13-v2.json"], "G13")
    series = g13["observations"]
    require(any(r["status"] == "risk" and sum(r["sectors"]) == 1920 for r in series)
            and series[-1]["status"] == "clear" and series[-1]["boot"] == 3, "residual")
    require(len(evidence["matrix"]) == 4 and all(t["p1"] == new and t["status"] == "clear"
            for t in evidence["matrix"]), "focused recheck")
    require([evidence["expiry"][x]["result"] for x in ("old", "new")] ==
            ["EXPIRED-ACCEPTED", "EXPIRED-REFUSED"], "deadline")
    ui, status = read("live2"), read("status")
    require(ui["dropped_202"] and ui["commit_http"] == [202, 409] and ui["jobs"] == 1
            and ui["managed"]["payload_sha256_match"] and ui["managed"]["bbl"] == "ready", "job")
    faults = read("partial-v2")
    require([r["case"] for r in faults] == ["sb0", "sb1"] and
            all(r["binaries"] == status["overlay"] for r in faults) and
            all(ui["kit"][k] == v for k,v in status["overlay"].items()), "guest binaries")
    arm = status["arm926"]
    for phase, result in [("before", "legacy"), ("services", "ready")]:
        require(arm[phase]["verdict"] == result and len(arm[phase]["rejected"]) == 5, phase)
    require(set(arm["loopback"]["deliveries"]) == {
        f"DELIVERY {proto} {step}" for proto in ("SMB311", "NFS3") for step in ("before", "after")
    }, "services")


def read_parent(root):
    return json.loads((root.parent / "v1/build.json").read_bytes())


def physical(root):
    def read(name):
        return json.loads((root / (name + ".json")).read_bytes())

    boot = read("installation")
    frozen = json.loads((root.parent / "v2/freeze-v2.json").read_bytes())
    require(boot["p1"] == frozen["p1_sha256"] and boot["phase"] == "installed"
            and boot["same_gpt"] and boot["new_boot"] and boot["same_md_notes"]
            and boot["p2_mounted"] and boot["assets_verified"] == 33, "installation")
    gaps, job = read("regions"), read("activation")
    require(job["commit"] == frozen["commit"] and gaps["operator_cancelled"], "inspection")
    require(len(gaps["members"]) == len(job["members"]) == len(job["legacy"]["members"]) == 2, "pair")
    for i, row in enumerate(job["members"]):
        old = job["legacy"]["members"][i]
        for field, size in (("all", 256), ("last8", 8)):
            part = gaps["members"][i][field]
            require(part["sectors"] == part["zero"] == size and
                    part["sha256"] == hashlib.sha256(bytes(512 * size)).hexdigest(), "gap")
        require(old["role"] == row["role"] == i and old["checksum"] and old["uuid_matches"]
                and old["legacy"] and row["checksum_ok"] and row["format"] == "1.0"
                and row["bbl"] == "provisioned_empty" and row["feature_map"] == old["feature"] == 0
                and row["data_offset_sectors"] == old["offset"] == 0
                and row["super_offset_sectors"] == old["super_sector"] == 3903891368
                and row["bbl_reserved_sectors"] == -row["bbl_offset_sectors"] == 8
                and row["space_before_bbl_sectors"] == 248
                and row["bbl_sha256"] == gaps["members"][i]["last8"]["sha256"], "member")
    status = job["post"]
    require(job["members"][0]["events"] == job["members"][1]["events"] and
            job["observations"][-1]["phase"] == "prepared" and status["same_boot"]
            and status["archive_verified"] and status["members_in_sync"] == 2
            and status["bad_blocks_entries"] == status["unacknowledged_entries"] == [0, 0]
            and status["md"] == "clean" and status["services"] == "restored"
            and job["export_files"] == 5, "activation")

    service = read("services")
    smb, nfs = service["isolated"], service["nfs_separate"]
    require(service["commit"] == frozen["commit"] and
            service["backup_match"] == {"entries": 17, "regular_files": 15}, "post data")
    require(smb["bytes_written"] == smb["bytes_read"] == 4096 and
            smb["combined_complete"] is False and smb["nfs_confirmed"] is False and
            all(smb[k] is True for k in ("smb_encrypted", "primary_denied", "active_policy_restored",
                                         "sftp_disabled_unchanged", "temporary_account_removed",
                                         "temporary_group_removed", "fixture_retired")), "isolated SMB")
    require(nfs["read_bytes"] == 8192 and nfs["write_bytes"] == 4096 and
            nfs["server_files_verified"] == 2 and nfs["unmounted"] and nfs["retired"], "separate NFS")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
    physical(Path(sys.argv[1]).parent / "phy-v1")
    print("PASS BBL-02-PHY offline and physical extracts")
