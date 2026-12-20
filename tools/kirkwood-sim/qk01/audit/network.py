"""Public QK-01 network summaries and offline verification, without a new guest."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(HERE), str(HERE.parent)]
import bridge
from calibration import Registry, VERSION
from k6.common import blob, canonical, decode, digest, require
from net_replay import replay
from qk import read

CANDIDATE = "8caabe228351774008f58f93c66f67821f08e9f4"
CASES = ("local","host","recheck")
R5 = {
    "r5-managed-auth-02/result.json": "b2d0348136965ed42dcce78cfcae8c61f128c5660f12f4cd2db8130cfde82c08",
    "r5-default-01/service.json": "a0d4aac40e66eba1fb26adb13349bd5863bc6f7f742d83be7d283bf44384521a",
}


def history():
    """Index the physical evidence under its own domain. Never pass it to the MAC."""
    registry = Registry("physical")
    entries = []
    for path, pin in R5.items():
        name = "wiki/docs/testing/evidence/samba-s1/" + path
        raw = blob(CANDIDATE, name)
        require(digest(raw) == pin, "physical receipt digest")
        record = decode(raw)
        require(record["performance_eligible"] is False, "unexpected timing eligibility")
        if "results" in record:
            data = record["results"]
            require(record["provider"] is None and record["fit_allowed"] is False
                    and record["raid_check"] is False and record["authenticated"] is True
                    and record["max_read_bytes"] == 8388608
                    and [r["profile"] for r in data] == ["S0","S1","S0"]
                    and all(r["integrity"] and r["bytes"] == 49*1048576 for r in data), "r5 GET")
            gets = len(data)
        else:
            require(record["gets"] == 0 and record["boot"]["stack"] == "S1"
                    and [r["profile"] for r in record["phases"]] == ["S1","S0","S1"], "r5 boot")
            gets = 0
        event = dict(schema=VERSION, source_kind="physical", op="index",
                     data=dict(contract="r5-h3-functional", manifest=pin, reason="functional-only-no-cost-pair"))
        entries.append(dict(commit=CANDIDATE, path=name, gets=gets, provider=None, event=event,
                            receipt=registry.apply(event)))
    return entries


def projection(frames):
    return [[f["t_us"], f["direction"], f["length"], f["service"]] for f in frames]


def reduce(folder, dest):
    dest.mkdir()
    report = {}
    for case in CASES:
        run = folder / case
        packet = read(run / "packet.json")
        bridge.validate(packet)
        spec, guest = packet["scenario"], packet["guest"]
        expected = "host" if case == "recheck" else case
        require(spec["network"] == expected and ("recheck" in spec) == (case == "recheck")
                and spec["id"] == ("raid1-fast" if case == "recheck" else "raid1-full"), "case")
        pred = read(run / "prediction.json")
        require(packet["digest"] == pred["input_sha256"] and not pred["quality"]["fit_allowed"]
                and not pred["quality"]["calibrated"], "unmatched prediction")
        frames = guest["guest"]["network"]["frames"]
        model = pred["network"]
        require(model["frames"] == len(frames) and model["fit_allowed"] is False, "MAC input")
        if case == "recheck":
            # Preserve enough to repeat this MAC experiment without distributing PCAP.
            trace = canonical(projection(frames)) + b"\n"
            with (dest/"geometry.json.gz").open("xb") as f:
                with gzip.GzipFile(filename="", fileobj=f, mode="wb", mtime=0) as compressed:
                    compressed.write(trace)
        counts = Counter((f["service"],f["direction"]) for f in frames)
        s = pred["storage"]
        require(s["offered"] == s["completed"] == len(guest["events"]) and
                guest["storage"]["check"]["mismatch"] == 0, "storage balance")
        report[case] = dict(source_kind="emulated", fit_allowed=False,
            acquisition=packet["run"]["acquisition_sha"], code_sha256=packet["run"]["code_sha256"],
            files={name:digest((run/name).read_bytes()) for name in
                   ("capture.json","packet.json","prediction.json","resources.json")},
            client_sha256=next((r["observations"]["nfs_host"]["library_sha256"]
                                for r in guest["services"] if "nfs_host" in r["observations"]), None),
            md_check=guest["storage"]["check"], member_requests=len(guest["events"]),
            member_completions=s["completed"], nfs_frames=counts["nfs","rx"]+counts["nfs","tx"],
            geometry_sha256=digest(canonical(projection(frames))), model=model,
            probes=pred["correlation"])
    require(len({r["acquisition"] for r in report.values()}) == 1 and
            len({r["code_sha256"] for r in report.values()}) == 1, "different acquisition sources")
    require(report["local"]["nfs_frames"] == 0 < report["host"]["nfs_frames"], "local vs host")
    for name,obj in (("results", report), ("physical", history())):
        (dest / (name + ".json")).write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n")


def verify(folder):
    expected = decode((folder/"results.json").read_bytes())["recheck"]
    with gzip.open(folder/"geometry.json.gz", "rb") as stream:
        raw = stream.read(2_000_000)
        require(len(raw) < 2_000_000, "unexpected trace size")
    rows = decode(raw)
    require(digest(canonical(rows)) == expected["geometry_sha256"], "geometry digest")
    frames = [dict(seq=i, t_us=t, direction=d, length=n, service=s)
              for i,(t,d,n,s) in enumerate(rows)]
    require(canonical(replay(frames)) == canonical(expected["model"]), "MAC replay mismatch")
    print("PASS", len(frames), "frames, captured and wire schedules")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("--export", type=Path)
    cli.add_argument("--compare-r5", action="store_true")
    args = cli.parse_args()
    if args.export:
        reduce(args.folder, args.export)
    out = args.export or args.folder
    verify(out)
    if args.compare_r5:
        require(history() == decode((out/"physical.json").read_bytes()), "physical archive drift")
        print("PASS r5 functional history, no fit")
