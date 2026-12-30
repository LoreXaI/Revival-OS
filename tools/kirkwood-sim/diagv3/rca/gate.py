"""Validate a completed isolated guest before using it as a functional MD test."""
from pathlib import Path
import json
import sys
if __package__:
    from .proof import check, classify, sha
else:
    from proof import check, classify, sha


def decision(record, fault):
    if record["bad_dsa"] or record["aborted"]:
        return "controller-diagnostic-only"
    if fault and (record["hostbyte"] != "0x00" or not record["sense_key_b"]):
        return "unclassified-error"
    return "md-read-recovery" if fault else "no-error-control"


def review(root):
    options = json.loads((root/"options.json").read_bytes())
    path = root/"fault0"
    start = json.loads((path/"start.json").read_bytes())
    pins = {k:sha(path/k) for k in ("console","start.json")}
    check(pins == json.loads((path/"end.json").read_bytes()),"closure")
    check(options["kernel"] == start["boot"]["kernel"],"kernel")
    check(options["nic"] == "none" and "opt01.synthetic=1" in options["cmdline"], "scope")
    check(start["case"] == ["raid1",2,"1.0"] and start["mode"] == "fault0","case")
    check("spare_rule" not in options and options["inject"] in
          ("ordinary", "fault", "deferred", "untagged"), "single-error protocol")
    fault = options["inject"] != "ordinary"
    if fault:
        rule = options["rule"].splitlines()
        for term in ('event = "none"', 'errno = "5"', 'iotype = "read"',
                     'sector = "34816"', 'once = "on"'):
            check(term in rule, "injection")
    text = (path/"console").read_text()
    record = classify(text, fault)
    check(not any("I/O error, dev" in line and
                 "I/O error, dev sdb, sector 34816 op 0x0:(READ)" not in line
                 for line in text.splitlines()),"additional I/O error")
    return dict(result=decision(record, fault), options=sha(root/"options.json"), **pins)


if __name__ == "__main__":
    report=review(Path(sys.argv[1]))
    print(json.dumps(report,indent=2,sort_keys=True))
    if report["result"] not in ("md-read-recovery","no-error-control"):
        sys.exit(2)
