"""Recompute historical K5 sector deltas from five immutable local Git packages."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess

PACKAGES = {
    "pause-02": "e93668261af071cc322365a92c9d3cbd47ee5a0e",
    "threshold-01": "ae3a9b3130222e4286f6b52367b559936666db6f",
    "threshold-replicate-01": "d467aa54dcf4077787d79926fd455dedab116bfe",
    "rx-01": "d4848a20a13b3d57e48633e4811cefefef8dd5e4",
    "validation-01": "a5e7acba405c4e00af4efe4fa7a882d64c572b1e",
}


def snapshot(data):
    rows = data["storage"]
    if len(rows) != 3 or any(x["controller_id"] != "pcie_7042" for x in rows):
        raise ValueError("unexpected hosts")
    result = {x["scope"]: x["read_sectors"] for x in rows}
    if set(result) != {"md", "member0", "member1"}:
        raise ValueError("unexpected membership")
    return result


def compare(window):
    before, after = [snapshot(window[k]) for k in ("before", "after")]
    delta = {k: after[k] - before[k] for k in before}
    if min(delta.values()) < 0 or delta != snapshot(window):
        raise ValueError("regression or inconsistent published delta")
    return dict(**delta, equal=delta["md"] == delta["member0"] + delta["member1"])


def extract():
    records = []
    for batch, commit in PACKAGES.items():
        def read(name):
            path = f"docs/evidence/v1.91-rc1/k5-exchange/{batch}/{name}"
            return subprocess.check_output(["git", "show", f"{commit}:{path}"],
                                           cwd=Path(__file__).parent)
        meta = json.loads(read("manifest.json"))
        data = read("windows.jsonl")
        digest = sha256(data).hexdigest()
        if (meta["batch_id"] != batch or meta["source_kind"] != "physical"
                or digest != meta["file_hashes"]["windows.jsonl"]):
            raise ValueError("wrong K5 baseline")
        for line, raw in enumerate(data.splitlines(), 1):
            w = json.loads(raw)
            if w["status"] != "success":
                records.append(dict(batch_id=batch, commit=commit, line=line, sha256=digest,
                                    run_id=w["run_id"], window_id=w["window_id"],
                                    status=w["status"], missing_reason=w["stop_reason"],
                                    equal=None))
                continue
            records.append(dict(batch_id=batch, commit=commit, line=line, sha256=digest,
                                run_id=w["run_id"], window_id=w["window_id"],
                                controller_id="pcie_7042", status=w["status"],
                                states=[next(r["state"] for r in w[k]["storage"]
                                             if r["scope"] == "md") for k in ("before","after")],
                                **compare(w)))
    return dict(source_kind="physical", sector_bytes=512, windows=records,
                matches=sum(r["equal"] is True for r in records))


if __name__ == "__main__":
    print(json.dumps(extract(), sort_keys=True, indent=2))
