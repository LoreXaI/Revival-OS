# SPDX-License-Identifier: GPL-3.0-or-later
"""One offline replay entry point for MEM-03. No writes by default."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from . import handoff, observer, replay, service, transfer
from .parity import require

FOLDER = replay.DATA.parent / "sim-v1"


def reports():
    observed = service.report()
    catalog = transfer.report()
    monitoring = observer.report()
    # Do not pass any physical validation outputs into the scenario generator.
    scenarios = handoff.report()
    return dict(service=observed, transfer=catalog, observer=monitoring, handoff=scenarios)


def encode(value):
    return (json.dumps(value, allow_nan=False, sort_keys=True, indent=2)+"\n").encode()


def publish(folder, data, revision):
    require(len(revision) == 40 and all(c in "0123456789abcdef" for c in revision),
            "source revision")
    payloads = {name+".json": encode(value) for name, value in data.items()}
    manifest = dict(topic="mem03-close", version="sim-v1", campaign="MEM-03", fit_allowed=False,
                    promotion=False, sources=dict(code=revision, path="tools/kirkwood-sim/qk01/mem03/closure",
                        evidence="a4e629076f54fcee2c11e66e1ac44fb0e83cfa2a", inventories=service.PINS),
                    conditions="TS-419P+, X0D parity, H3 stock A/A. One simulated core, no feedback.",
                    units="ns, bytes, 128 KiB reader units, ticks at 100 Hz, percentages",
                    limits="Matched physical intervals, conditional scenarios and domain lookup. No MD cost transfer.",
                    reproduce="cd tools/kirkwood-sim/qk01 && python3 -B -m mem03.closure.consolidate --verify",
                    attachments={k:sha256(v).hexdigest() for k,v in payloads.items()})
    payloads["manifest.json"] = encode(manifest)
    payloads["SHA256SUMS.txt"] = "".join(
        f"{sha256(v).hexdigest()}  {k}\n" for k,v in sorted(payloads.items())).encode()
    folder.mkdir(exist_ok=False)
    for name, blob in payloads.items():
        (folder/name).write_bytes(blob)


def verify(folder, data):
    manifest = json.loads((folder/"manifest.json").read_bytes())
    require(manifest["fit_allowed"] is False and manifest["promotion"] is False and
            manifest["sources"]["inventories"] == service.PINS, "metadata")
    hashes = {}
    for key, value in data.items():
        name = key+".json"
        blob = (folder/name).read_bytes()
        require(blob == encode(value), "replay drift: "+name)
        hashes[name] = sha256(blob).hexdigest()
    require(manifest["attachments"] == hashes, "attachments")
    hashes["manifest.json"] = sha256((folder/"manifest.json").read_bytes()).hexdigest()
    require(set(p.name for p in folder.iterdir()) == set(hashes) | {"SHA256SUMS.txt"}
            and (folder/"SHA256SUMS.txt").read_bytes() ==
            "".join(f"{h}  {k}\n" for k,h in sorted(hashes.items())).encode(), "inventory")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--verify", action="store_true", help="compare with the published sim-v1")
    mode.add_argument("--out", type=Path, help="create a new directory, requires --revision")
    parser.add_argument("--revision", help="full source commit used for a new bundle")
    args = parser.parse_args()
    if bool(args.out) != bool(args.revision):
        parser.error("--out and --revision must be supplied together")
    data = reports()
    if args.out:
        publish(args.out, data, args.revision)
    if args.out or args.verify:
        verify(args.out or FOLDER, data)
    r = data["service"]
    print("Physical X0D, arm4regs vs DMA0 QD1, reader change at 500 ms: %.3f%%" %
          r["measured_paired_pct"])
    print("Mapping + release %.3f ms, native call %.3f ms (elapsed medians)" %
          (r["median_map_release_ns"]/1e6, r["median_native_call_ns"]/1e6))
    print("Replayed %d scalar-series arms, %d native-series arms, %d diagnostics, %d stock GET" %
          (r["scalar_series_windows"], len(r["native_rows"]),
           r["diagnostics"], len(data["observer"]["windows"])))
    print("Counterfactual only. Conditional reader change (%) at 500 ms")
    for row in data["handoff"]["rows"]:
        print("%-18s sleep/scalar %+6.2f   sleep/do_3 %+6.2f   poll/do_3 %+6.2f" %
              (row["case"], row["sleep_vs_scalar_pct"], row["sleep_vs_do3_pct"], row["poll_vs_do3_pct"]))
    print("No fit or promotion. %d domain entries." % len(data["transfer"]["rows"]))


if __name__ == "__main__":
    main()
