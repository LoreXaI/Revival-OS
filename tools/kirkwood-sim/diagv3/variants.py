"""Cross-check paired kernels, unchanged modules and the out-of-kit RAID1 object."""
from pathlib import Path
import hashlib
import json
import sys


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(ok, label):
    if not ok:
        raise ValueError(label)


def report(base, combined, tx, ra, rr):
    kernels = {}
    mods = None
    for name, receipt, first, second in (
        ("TX", tx, "target", "replica"), ("TX-RA", ra, "tra", "rra")
    ):
        kit = json.loads(receipt.read_bytes())
        keys = ("config", "dtb", "p1", "rootfs", "modules_digest", "rollback",
                "return_prefix", "symvers", "compared_modules")
        require(kit["compared_modules"] == 50 and kit["installed"] is False, "kit status")
        composition = {key: kit[key] for key in keys}
        if name == "TX":
            common = composition
        require(composition == common, "composition drift")
        for stem in (first, second):
            root = base/stem
            for rel, expected in kit["artifacts"].items():
                require(digest(root/rel) == expected, (stem, rel))
            require(digest(root/"obj/Module.symvers") == kit["symvers"], "exports")
            current = {str(f.relative_to(root/"obj")): digest(f)
                       for f in (root/"obj").rglob("*.ko")}
            if mods is None:
                mods = current
            require(mods == current and len(current) == 50, "modules")
        kernels[name] = dict(receipt=digest(receipt), artifacts=kit["artifacts"],
                             uImage=kit["uImage"], forward=kit["forward"])
    trial = base/"trr/obj"
    alt = {str(f.relative_to(trial)): digest(f) for f in trial.rglob("*.ko")}
    path = "drivers/md/raid1.ko"
    require(alt.keys() == mods.keys() and
            [k for k in mods if mods[k] != alt[k]] == [path], "RR isolation")
    require(digest(trial/"vmlinux") == kernels["TX"]["artifacts"]["obj/vmlinux"],
            "built-in drift")
    require(digest(rr) == "7f35b8d4b4c2f149cdc16ae8fd60f0d07eb71fab336b2a7f11623cf19bc0e101",
            "RR stripped")
    guests = {name:digest(p/"obj/arch/arm/boot/zImage") for name, p in
              [("TX",base/"guest"), ("RA",base/"gra"), ("RR",base/"grr"),
               ("RA+RR",combined)]}
    require(kernels["TX"]["receipt"] == "bdd81c717287266fc8c6c30c7bb8c2d60c318fdb435aed14a3873d8ee0437201"
            and kernels["TX-RA"]["receipt"] == "fe802db15776bf40fefceef58d24a8b8a7d40762e306219981c9b1675fbf07f0",
            "release identity")
    return dict(common=common, kernels=kernels, modules_identical=len(mods), guests=guests,
                RR=dict(native=mods[path], trial=alt[path], stripped=digest(rr),
                        included_in_p1=False))


if __name__ == "__main__":
    print(json.dumps(report(*map(Path, sys.argv[1:])), indent=2, sort_keys=True))
