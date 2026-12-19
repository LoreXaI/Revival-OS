"""Fixed external arrivals in ns. No completion-controlled demand."""
from random import Random

STAGES = (("r4", 64), ("c1", 64), ("c2", 64))
CREDITS = STAGES + tuple((s, n) for s in ("c1", "c2") for n in (16, 32, 48))
SEEDS = (17, 47, 83)
COSTS = ("low", "mid", "high")
HORIZON = 6_000_000
# Freeze the families (including ablations) before fitting anything.
FAMILIES = {("edge", "light"): "train", ("spaced", "light"): "train", ("burst", "light"): "train",
            ("spaced", "busy"): "validation", ("burst", "busy"): "test"}
MASKS = {"eth": ("tx", "rx"), "disk": ("sata",), "both": ("tx", "rx", "sata"),
         "all": ("tx", "rx", "sata", "app")}


def arrivals(network, disk, seed, mask="all"):
    period, phase = {"spaced": (400_000, 80_000), "edge": (400_000, 320_000), "burst": (155_000, 250_000)}[network]
    spacing = {"light": 430_000, "busy": 70_000}[disk]
    rand = Random(seed)
    events = []
    for i in range(12):
        t = i * period + rand.randrange(5000)
        events += [(t, "rx", 40), (t + phase + rand.randrange(5000), "tx", 63),
                   (t + 251_000, "app", 512)]
    for i in range(0, 4_800_000, spacing):
        t = i + rand.randrange(15_000)
        events += [(t, "sata", 0), (t + rand.randrange(15_000), "sata", 1)]
    return sorted(e for e in events if e[1] in MASKS[mask])


def shifted(offset):
    return sorted([(0, "tx", 32), (3000, "app", 128), (offset, "sata", 0)])


def seed_for(split, base):
    return {"train":0,"validation":100,"test":200}[split] + base
