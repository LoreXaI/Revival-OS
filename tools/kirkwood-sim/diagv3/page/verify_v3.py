"""Check both V3 kernels against the kit2 module contract."""
from pathlib import Path
import json
import sys
from audit import inspect, need


def main(work, evidence):
    objects = json.loads(evidence.read_bytes())
    result = {}
    for kind in ("target", "tra"):
        row = inspect(work / kind / "obj", ())
        need(row["modules"] == objects["kit2"]["modules"], "module drift")
        result[kind] = row
    return result


if __name__ == "__main__":
    print(json.dumps(main(*map(Path, sys.argv[1:])), indent=2, sort_keys=True))
