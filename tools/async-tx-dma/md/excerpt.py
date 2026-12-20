"""Publish a small deterministic excerpt of a previously reconciled MD report."""
import argparse
from hashlib import sha256
import json
from pathlib import Path


def excerpt(raw):
    report = json.loads(raw)
    if report["schema"] != "xor-guest-v1" or report["hardware_observed"]:
        raise ValueError("unexpected MD scope")
    records = {}
    for mode in ("OFF", "ON"):
        profile = report["profiles"][mode]
        cases = profile["cases"]
        records[mode] = dict(
            config_sha256=profile["build"]["kernel/.config"],
            zImage_sha256=profile["build"]["kernel/arch/arm/boot/zImage"],
            imports=profile["channel_imports"],
            boots=len(cases), filesystems_ok=sum(c["e2fsck"] for c in cases),
            readonly_reassembly=sum(c["reassembled_ro"] for c in cases),
            digest_checks=sum(c["sha_checks"] for c in cases),
            healthy_checks=sum(c["checks"] for c in cases),
            replacements={c["case"]: c["replacements"] for c in cases if c["replacements"]})
    return dict(schema="xor-guest-excerpt-v1", source_sha256=sha256(raw).hexdigest(),
                geometry_sha256=report["geometry_control_sha256"],
                scope=report["scope"], hardware_observed=False, calibration=False,
                profiles=records, file_sha256=report["identities"]["file_sha256"],
                historical_rescue_attested=bool(report["rescue"]))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("report", type=Path)
    print(json.dumps(excerpt(cli.parse_args().report.read_bytes()), indent=2, sort_keys=True))
