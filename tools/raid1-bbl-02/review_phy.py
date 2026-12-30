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


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
    print("PASS BBL-02-PHY offline")
