"""Confronto retrospettivo RC8 sul TS-419P+. Legge esclusivamente l'estratto pubblico."""
import argparse
import csv
import io
import json
from math import isfinite
from pathlib import Path
from statistics import mean, median

from . import Registry, VERSION, decode, digest, require

FILE = "cesa-rc8.tsv"
PIN = "a770057cd03be7363c8f1385f8f5c4d95fbb38039fd229477e2ca664c1016fb4"
METRICS = ("smb_MiB_s", "recheck_MiB_s")
MODES = ("off/off", "on/on", "on/off", "off/on", "off/on", "on/off", "on/on", "off/off")


def cases():
    for direction in ("get", "put"):
        for i, mode in enumerate(MODES, 1):
            yield f"AB-{direction}-g{i}-1", "AB", direction, mode
    for i in range(1, 67):
        direction = "get" if i % 2 else "put"
        yield f"sustain-{direction}-{i:02}", "sustain", direction, "on/on"


def diagnostic(raw):
    """Only on/on is common to both phases. Never estimate a parameter on sustain."""
    rows = csv.DictReader(io.StringIO(raw.decode("utf-8")), delimiter="\t")
    reference = {"get": [], "put": []}
    sustained = {"get": [], "put": []}
    for row, expected in zip(rows, cases(), strict=True):
        mode = row["cesa_rtorrent"] + "/" + row["cesa_smb"]
        direction = row["direzione"]
        require((row["record"], row["fase"], direction, mode) == expected, "sequence")
        require(row["fit_allowed"] == "False", "policy")
        require(row["byte_smb"] == "25165824" and row["pezzi"] == "385", "workload")
        for key in (*METRICS, "sovrapposizione_s"):
            value = float(row[key])
            require(isfinite(value) and value > 0, "missing or invalid measurement")
            row[key] = value
        if mode == "on/on":
            target = reference if row["fase"] == "AB" else sustained
            target[direction].append(row)

    results = []
    for metric in METRICS:
        pooled = median(r[metric] for group in reference.values() for r in group)
        for direction, records in sustained.items():
            conditional = median(r[metric] for r in reference[direction])
            scores = {}
            for label, estimate in (("pooled", pooled), ("directional", conditional)):
                errors = [estimate - r[metric] for r in records]
                scores[label] = dict(reference=estimate, mae=mean(map(abs, errors)),
                                     bias=mean(errors), max_abs=max(map(abs, errors)))
            results.append(dict(direction=direction, metric=metric, n=len(records), **scores))
    return results


def review(directory):
    source = (directory / "manifest.json").read_bytes()
    meta = decode(source)
    raw = (directory / FILE).read_bytes()
    require(meta["topic"] == "archivio-hw1" and meta["version"] == "v1", "edition")
    require(meta.get("fit_allowed") is False, "manifest policy")
    require(digest(raw) == PIN == meta["attachments"][FILE], "RC8 digest")
    event = dict(schema=VERSION, source_kind="physical", op="index",
                 data=dict(contract="rc8-hw1-v1", manifest=digest(source),
                           reason="observed-single-session-no-forecast"))
    receipt = Registry("physical").apply(event)
    return dict(event=event, receipt=receipt, attachment_sha256=PIN,
                retrospective=diagnostic(raw))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--event", action="store_true", help="Emette solo la voce di catalogo QK-01")
    args = parser.parse_args()
    result = review(args.directory)
    print(json.dumps(result["event"] if args.event else result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
