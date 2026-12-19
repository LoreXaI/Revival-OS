#!/usr/bin/env python3
"""Check bounded delivery and quiescence using the Orion fixture's model."""
import argparse
import csv
import hashlib
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
PROP = runpy.run_path(str(HERE / "check-propagation.py"))
FIELDS = ("profile", "phase", "missed", "horizon_ticks", "stable_ticks",
          "cases", "initial_events", "late_events",
          "served_events", "max_settle_tick", "max_entries_between_service",
          "max_consecutive_none", "max_empty_polls", "max_poll_ticks",
          "cases_repeated_entries", "cases_repeated_empty_polls",
          "late_on_refusal", "main_rearms_after_refusal", "verdict")


def fixture():
    # Keep the original runner, CSV schema and all driver extracts untouched.
    text = (HERE / "propagation.c").read_text()
    prefix, reset = text.split("static void run_core(", 1)
    body = PROP["section"](reset, "    memset(&counts,", "    for (unsigned step=")
    anchors = {
        "ON_SHARED_PROBE };": "ON_SHARED_PROBE, AFTER_REARM };",
        "    inject(late_event);": """
    /* Same-kind reinjection is legal only after consuming the first event.
     * Each new generation gets a fresh token in the queue stubs. */
    assert((served & sent & late_event) == (sent & late_event));
    served &= ~late_event;
    sent &= ~late_event;
    inject(late_event);
    if (drop_late) /* isolated negative control */
        raw[MAIN] = raw[EXT] = 0;""",
    }
    for old, new in anchors.items():
        if prefix.count(old) != 1:
            raise ValueError(f"unexpected progress anchor {old}")
        prefix = prefix.replace(old, new)
    return prefix + """
static void reset(unsigned first, enum rearm when, unsigned late,
                  bool foreign, enum core_case control)
{
""" + body + "}\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("r4", "a", "b", "core-tree"):
        parser.add_argument("--"+name, type=Path, required=True)
    args = parser.parse_args()
    output = csv.DictWriter(sys.stdout, fieldnames=("stage", *FIELDS), lineterminator="\n")
    output.writeheader()
    with tempfile.TemporaryDirectory() as work:
        tmp = Path(work)
        (tmp/"core.h").write_text(PROP["extract_core"](args.core_tree)[0])
        (tmp/"fixture.h").write_text(fixture())
        for stage, source in (("R4", args.r4), ("05A", args.a), ("05B", args.b)):
            data = source.read_bytes()
            print(stage, hashlib.sha256(data).hexdigest(), file=sys.stderr)
            for name, body in PROP["extract"](data.decode(), stage == "R4").items():
                (tmp/name).write_text(body)
            binary = tmp/"progress"
            subprocess.run(
                ["cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter",
                 "-O1", "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                 "-no-pie", "-I", tmp, "-DSTAGE_"+stage, HERE/"progress.c", "-o", binary],
                check=True,
            )
            data = subprocess.check_output([binary], text=True, timeout=30)
            rows = list(csv.DictReader(data.splitlines(), fieldnames=FIELDS))
            phases = {"complete", "main", "after-poll"}
            if stage == "05B":
                phases.add("ext")
            expected = {(phase, missed) for phase in phases for missed in ("0", "1")}
            sweep = [row for row in rows if row["profile"] == "sweep"]
            if len(rows) != len(expected)+3 or {(r["phase"], r["missed"]) for r in sweep} != expected:
                raise ValueError(f"{stage}: incomplete matrix")
            for row in rows:
                if None in row or None in row.values():
                    raise ValueError("unexpected progress output")
                if row["profile"] == "sweep":
                    if (row["verdict"] != "delivered-quiet" or int(row["cases"]) != 192*49
                            or int(row["served_events"]) != 2*192*7*12):
                        raise ValueError(f"{stage}: unexpected progress totals {row}")
                output.writerow({"stage": stage, **row})
            print(stage, sum(int(r["cases"]) for r in sweep), "sweep cases delivered,",
                  "horizon", rows[0]["horizon_ticks"], "stable", rows[0]["stable_ticks"],
                  "controls:", *(f"{r['profile']}={r['verdict']}" for r in rows if r not in sweep),
                  file=sys.stderr)


if __name__ == "__main__":
    main()
