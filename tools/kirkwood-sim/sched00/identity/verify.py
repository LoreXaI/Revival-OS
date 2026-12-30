"""Reconcile immutable SCHED-00 release, diagnostic and simulation inputs."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

CAND = "4734d020ddaf403c74d56a5a42178eb82eaf291a"
DIAG = "01728f3fee48c6d4e506a11a4c54e12a95b4410a"
RAID = "11f62d77d875f4bd9d5f309120771cd2bef9480f"
SIM = "e6eb48382773b84af0e2c61d062f452ffea8f821"
WINDOWS = ("v2/ref-solo-01", "v3/ldmia-solo-01", "v5/r-solo-02",
           "v5/ru-solo-03", "v6/u-solo")


def require(ok, label):
    if not ok:
        raise ValueError(label)


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def git(*args):
    return subprocess.check_output(["git", "--no-replace-objects", *args],
                                   env=dict(os.environ, GIT_NO_LAZY_FETCH="1"))


def inventory():
    sources = {}

    def fetch(commit, path):
        data = git("show", commit + ":" + path)
        sources.setdefault(commit, {})[path] = digest(data)
        return data

    def evidence(commit, name):
        folder, file = ("wiki/docs/testing/evidence/" + name + ".json").rsplit("/", 1)
        sums = git("show", commit + ":" + folder + "/SHA256SUMS.txt")
        blob = fetch(commit, folder + "/" + file)
        require([digest(blob), file] in [line.split() for line in sums.decode().splitlines()], name)
        return json.loads(blob)

    original = evidence(CAND, "p4/installazione-96-v1/avvio")
    composition = evidence(CAND, "p4/consolidamento-96-v1/composition")
    require(original["pair_sha256"] == composition["forward"] and
            original["p1_sha256"] == composition["inputs"]["usb-forward/P4.ext4"], "96")
    release = evidence(CAND, "raid1-191/v1/candidate-release")
    install = evidence(CAND, "raid1-191/v1/install")
    selected = evidence(CAND, "raid1-191/v1/modules")
    full = evidence(RAID, "raid1-opt-02/v1/modules")
    boots = evidence(RAID, "raid1-opt-02/v6/boots-7")
    sim = evidence(SIM, "mem04c-pcie/opt02-v2/data")
    fetch(SIM, "tools/kirkwood-sim/raid1_opt02/opt02.py")
    require(install["modules_sha256"] == boots["modules_sha256"] ==
            sources[RAID]["wiki/docs/testing/evidence/raid1-opt-02/v1/modules.json"], "modules")
    require(install["candidate_release_sha256"] ==
            sources[CAND]["wiki/docs/testing/evidence/raid1-191/v1/candidate-release.json"], "release")
    variants = full["variants"]
    for name, modules in selected["variants"].items():
        require(modules == variants[name], name)
    require(selected["config"] == full["config"], "H3 config")

    def notes(v):
        return {name: data["note_sha256"] for name, data in variants[v].items()}

    roots = {}
    for boot in boots["transitions"] + install["transitions"]:
        variant = boot["target"]
        require(boot["loaded"] == notes(variant), "boot notes " + variant)
        require(roots.setdefault(variant, boot["p1"]) == boot["p1"], "p1 " + variant)
    require(roots["REF"] == release["reference_p1_sha256"] != original["p1_sha256"], "REF")
    require(roots["LDMIA-U"] == release["p1_sha256"], "U")
    require(notes("LDMIA-R-U")["md-mod"] != notes("LDMIA-U")["md-mod"], "R")
    for path in WINDOWS:
        sample = evidence(RAID, "raid1-opt-02/" + path)
        variant = sample["variant"]
        entry = sim["windows"][variant]
        require(entry["sha256"] == sources[RAID]["wiki/docs/testing/evidence/raid1-opt-02/" + path + ".json"]
                and entry["parent_sha256"] == sample["parent_sha256"], path)
        expected = notes(variant)
        # REF recorded only the raid1 note in its measurement window.
        md = None if variant == "REF" else expected["md-mod"]
        require(sample["live_note_sha256"] == dict(md_mod=md, raid1=expected["raid1"]), path)

    def opt(file):
        return evidence(CAND, "opt-01/v1/" + file)

    current = opt("install")
    root = opt("root")
    require(current["new_boot"] and current["phase"] == "installed", "boot")
    require(current["p1"] == root["p1"] == opt("guest")["primary"], "OPT-01")
    require(current["rollback"] == root["rollback"] == roots["LDMIA-U"], "rollback")
    require(current["live_notes"] == release["live_notes"] == notes("LDMIA-U"), "retained modules")
    require(current["files"] == root["after"] and len(current["files"]) == 3, "files")
    tx = "/usr/lib/revival/samba-s1/tx.so"
    lib = opt("libraries")["profiles"]
    require(root["before"][tx] == lib["REF"]["service"], "S1 REF")
    require(current["files"][tx] == lib["CTR"]["service"], "S1 CTR")
    require(current["files"]["/usr/lib/libtorrent.so.21.0.0"] == opt("mc14")["mc14"]["library"], "MC14")
    require([x["v"] for x in opt("smb")["samples"]] == ["REF", "CTR", "U8", "U8", "CTR", "REF"], "SMB")

    diag = evidence(DIAG, "phy01-diag/v1/diag")
    review = evidence(DIAG, "phy01-diag/v1/review")
    require(review["uimage"]["embedded_dtb_sha256"] == diag["dtb"] == composition["dtb"], "DTB")
    md = next(m for name, m in review["modules"].items() if name.endswith("/md-mod.ko"))
    require(md["p1_original_sha256"] == variants["REF"]["md-mod"]["sha256"] and
            md["new_sha256"] == diag["module_sha256"]["drivers/md/md-mod.ko"], "DIAG md-mod")
    require(full["inputs"]["vmlinux"] == composition["artifacts"]["obj/vmlinux"], "H3 vmlinux")
    compare = evidence(DIAG, "phy01-diag/raid1-v1/result")
    require(not diag["installed"] and not diag["signed_for_device"], "DIAG status")
    require(roots["REF"] == diag["return_p1"] == compare["base"]["p1_sha256"], "DIAG return")
    require(diag["p1"] == compare["diag"]["p1_sha256"], "DIAG")
    require(compare["base"]["module_sha256"] == compare["diag"]["module_sha256"] ==
            variants["REF"]["raid1"]["sha256"] != variants["LDMIA-U"]["raid1"]["sha256"], "DIAG raid1")
    require(diag["rollback"] == original["pair_sha256"], "NOR 96")

    code = opt("manifest")["code"]
    base, u = release["source_commit"], release["candidate_commit"]
    for path in ("apps/rtorrent/cesa/build.sh", "apps/rtorrent/cesa/chunk-preload.patch",
                 "buildroot/full-system/samba-s1/format.h"):
        require(fetch(code, path) == git("show", CAND + ":" + path), path)
    series = "kernel/patches/6.12/series"
    before, after = [fetch(c, series).decode().splitlines() for c in (base, u)]
    require(after[:-2] == before and after == fetch(code, series).decode().splitlines(), series)
    for path in before[-2:]:
        require(fetch(base, path) == fetch(code, path), path)
    for path in after[-2:]:
        require(digest(fetch(code, path)) == release["patches_sha256"][Path(path).name], path)
    tree = "buildroot/full-system/storage-maintenance"
    tree_ids = {git("rev-parse", c + ":" + tree).decode().strip() for c in (base, u, code, CAND)}
    require(len(tree_ids) == 1, tree)
    return {
        "schema": "sched00-identity-v1", "sources_sha256": sources,
        "code": {"REF": base, "LDMIA-U": u, "OPT-01": code},
        "maintenance_tree": tree_ids.pop(), "config_sha256": full["config"],
        "p1_sha256": {"96-initial": original["p1_sha256"], **roots, "OPT-01": current["p1"],
                      "PHY-01-DIAG-offline": diag["p1"]},
        "modules_sha256": {v: {m: x["sha256"] for m, x in variants[v].items()} for v in roots},
        "opt01_live_notes_sha256": current["live_notes"], "opt01_files_sha256": current["files"],
        "ref_window_md_mod_note": None,
        "dtb_96_diag_sha256": diag["dtb"], "nor_96_pair_sha256": composition["forward"],
        "diag_md_mod_sha256": diag["module_sha256"]["drivers/md/md-mod.ko"],
    }


if __name__ == "__main__":
    result = json.dumps(inventory(), indent=2, sort_keys=True) + "\n"
    if sys.argv[1:] == ["--print"]:
        print(result, end="")
    elif sys.argv[1:]:
        raise SystemExit("usage: verify.py [--print]")
    else:
        require(Path(__file__).with_name("identity.json").read_bytes() == result.encode(), "identity.json")
        print("PASS SCHED-00 identity")
