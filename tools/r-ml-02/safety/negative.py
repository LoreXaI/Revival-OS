"""Replay checks for rejected evidence. No boot and no write."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import report


def reject(data):
    try:
        report.report(data)
    except ValueError:
        return
    raise AssertionError("altered session accepted")


def changed(data, tag, mode="functional", light=False):
    duplicate = deepcopy(data)
    case, = (b for b in duplicate if b["inputs"]["tag"]==tag and b["inputs"]["mode"]==mode
             and b["session"].startswith("light/")==light)
    return duplicate, case


def run(data):
    report.report(data)
    reject(data[:-1])
    reject(data+data[:1])
    bad, case = changed(data, "C4", light=True)
    case["inputs"]["kit"]["raid1.ko"] = "0"*64
    reject(bad)
    bad, case = changed(data, "REF", "fault0")
    case["read_errors"] = []
    reject(bad)
    bad, case = changed(data, "C4")
    case["markers"].remove("RECOVERY-VERIFIED")
    reject(bad)
    for name, field, position, value in (
        ("surplus",7,1,0),      # lost reuses
        ("native",7,6,1),       # lifecycle or stale state
        ("eight",7,8,31),       # reserve touched without emergency
        ("emergency",6,12,0),   # missed native draw
        ("partial",6,9,64),     # falsely complete growth
        ("tail-check",7,11,0),  # missed difference
        ("pressure",6,2,0),     # missing releases
    ):
        bad, case = changed(data,"LDMIA")
        index, = (i for i,x in enumerate(case["records"]) if x.startswith("LEDGER "+name+" "))
        parts = case["records"][index].split()
        values = parts[field].split(",")
        values[position] = str(value)
        parts[field] = ",".join(values)
        case["records"][index] = " ".join(parts)
        reject(bad)
    print("12 exclusions verified")


if __name__ == "__main__":
    run(json.loads((Path(sys.argv[1])/"safety-samples.json").read_text()))
