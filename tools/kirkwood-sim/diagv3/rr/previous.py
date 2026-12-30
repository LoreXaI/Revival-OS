"""Preserve original check outcomes separately from V3 ordinary read retries."""
from hashlib import sha256
import json
from pathlib import Path
import sys


def report(archive):
    result = {}
    for case in ("compat", "confirm", "ref", "unwatched"):
        folder = archive / case / "fault0-00"
        data = (folder / "console").read_bytes()
        row = dict(start=sha256((folder / "start.json").read_bytes()).hexdigest(),
                   console=sha256(data).hexdigest(),
                   end=(folder / "end.json").is_file(), dsa=b"bad DSA" in data,
                   abort=b"ABORT operation complete" in data,
                   finish=b"FINISH rc=0" in data)
        if b"FAULT-BEGIN" not in data or (row["end"], row["finish"]) != (case != "compat",)*2:
            raise ValueError(case)
        result[case] = row
    if result["compat"]["start"] != result["confirm"]["start"]:
        raise ValueError("different starts")
    return dict(check_only=result, timeout_cause=None)


if __name__ == "__main__":
    print(json.dumps(report(Path(sys.argv[1])), indent=2, sort_keys=True))
