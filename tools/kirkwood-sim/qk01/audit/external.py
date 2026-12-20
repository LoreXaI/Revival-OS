"""Re-validate pinned physical K5/K6 data; project only retrospective control facts."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
import tempfile

QK = Path(__file__).resolve().parents[1]
SIM = QK.parent
sys.path[:0] = [str(QK), str(SIM)]
from adapters.holdout import inputs, NOTES
from k6.common import ROOT, blob, decode, require
from k6.provider import generate, REVISION, SAMBA

SIM_REVISION = "ee95a8b1243a0d8f0f71a6054ba265b4a4733552"
BATCH = "pause-02"
PIN = "b56ee86f6a17621141e44811a8e297a0d76a2d898292e07bc90f3dd90bb8e9f9"
DTB = "d0f1a865bbe99b5a4d41a97827a1626229eb04851b00c481af2d8aea114488bb"


def k5():
    summary, rows = inputs(REVISION, BATCH, ROOT)
    require(summary["manifest_sha256"] == PIN and summary["supersedes"] == "pause-01"
            and summary["new_windows"] == 0, "K5 changed")
    observations = []
    for w in rows:
        require(w["session_id"] == "s1" and w["status"] == "success" and
                w["md_state"] == "idle" and w["integrity"] is True, "K5 scope")
        require(w["provider"] is None and (w["rx_usec"], w["tx_usec"]) == (250, 0), "K5 profile")
        read = {d["scope"]: d["read_sectors"] for d in w["storage"]}
        require(all(d["controller_id"] == "pcie_7042" and d["port"] is None
                    for d in w["storage"]), "unsupported controller or port inference")
        # No journal-to-READ correlation, no cross-clock duration and no synthetic events.
        nfs = {0: "off", 8388608: "limited", None: "free"}[w["nfs_offer_Bps"]]
        require((w["nfs_verified_bytes"] > 0) == (nfs != "off"), "K5 NFS demand")
        observations.append(dict(
            run=w["run_id"], window=w["window_id"], read_B=w["read_actual_bytes"],
            negotiated_B=w["negotiated_read_bytes"], nfs=nfs, nfs_offer_Bps=w["nfs_offer_Bps"],
            verified_B={k: w[k + "_verified_bytes"] for k in ("smb", "nfs")},
            read_sectors_512=read, members_minus_md_sectors=read["member0"]+read["member1"]-read["md"],
            provider=None, missing_reason=w["missing_reason"]["provider"]))
    require(len(observations) == 14, "K5 window count")
    return dict(batch=BATCH, manifest_sha256=PIN, session="s1", kind="physical_aggregate",
                counts=summary["counts"], supersedes="pause-01", replay_events=0,
                app_clock="client-monotonic", counter_clock="nas-uptime",
                controller="pcie_7042", ports="unknown", md_state="idle", rows=observations)


def k6():
    with tempfile.TemporaryDirectory() as work:
        dest = Path(work) / "provider"
        report = generate(dest)
        for name in ("manifest.json", "production.json", "windows.jsonl"):
            original = blob(SIM_REVISION, "tools/kirkwood-sim/k6/examples/provider/" + name)
            require((dest / name).read_bytes() == original, "K6 reproduction " + name)
        rows = [decode(s) for s in (dest / "windows.jsonl").read_bytes().splitlines()]
    require(report["fit_allowed"] is False and len(rows) == 42 and
            {w["session_id"] for w in rows}.isdisjoint({"s1", "s3"}), "K6 partition")
    require(all(b["build"] == NOTES and b["dtb"] == DTB for b in report["batches"]),
            "K6 reference build")
    observed = [x for x in rows if x["mode"] == "scheduled_gets"]
    require(len(observed) == 6 and all(x["session_id"] == "s12" and x["integrity"] and
            x["smb_bytes"] == 48 * 2**20 and x["nfs_bytes"] > 0 for x in observed),
            "K6 fixed-work control")
    return dict(accepted=report["accepted"], batches={b["path"].split("/")[-1]: b["manifest_sha256"]
                for b in report["batches"]}, status=report["status"], attribution=report["attribution"],
                digest=report["windows"]["sha256"], fixed_work=dict(
                    batch="cesa-matched-01", session="s12", read_B=122880, nfs_offer_Bps=8388608,
                    smb_verified_B_per_run=48 * 2**20, runs=len(observed),
                    classes=Counter(x["evidence"]["class"] for x in observed)))


def compare(packet, history):
    from bridge import validate
    validate(packet)
    data = packet["guest"]
    require(packet["run"]["source_kind"] == "emulated", "only guest comparisons")
    rows = []
    for service in data["services"]:
        if not service["smb_read_B"]:
            continue
        require(service["verified"] is True, "incomplete guest assertion")
        nfs = service["nfs"]
        cap = service["smb_read_B"]
        largest = max(service["observations"]["get"]["chunks_B"])
        wanted = [r for r in history["K5"]["rows"] if r["read_B"] == cap and
                  r["nfs"] == nfs]
        eligible = [r for r in wanted if r["negotiated_B"] == service["negotiated_B"]]
        paired = cap == 122880 and nfs == "limited"
        rows.append(dict(service=service["id"], target_read_B=cap, guest_verified=True,
                         guest_negotiated_B=service["negotiated_B"], nfs_requested=nfs,
                         guest_largest_chunk_B=largest, observed_limit=largest == cap,
                         k5_requested_shape_matches=[w["run"] for w in wanted],
                         k5_same_negotiated=[w["run"] for w in eligible],
                         k6_same_requested_read_with_limited_nfs=history["K6"]["fixed_work"]["runs"] if paired else 0,
                         guest_geometry=data["storage"]["geometry"],
                         comparable="successful file integrity and workload class only",
                         predictions_on_silicon=None))
    return dict(packet_sha256=packet["digest"], services=rows,
                scope="retrospective; different endpoints, network, offered volume and maintenance state")


def reference():
    return dict(schema="qk-v1/external-control", scope="retrospective", fit_allowed=False,
                blind=False, simulator=SIM_REVISION, ethernet=REVISION, samba=SAMBA,
                kernel_notes_sha256=NOTES, dtb_sha256=DTB, profile="C2+C0 250/0", K5=k5(), K6=k6())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("packet", nargs="?", type=Path)
    args = cli.parse_args()
    result = reference()
    if args.packet:
        result["comparison"] = compare(decode(args.packet.read_bytes()), result)
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
