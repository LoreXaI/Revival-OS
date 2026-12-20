"""Reduce complete runs, retain two compact evidence packets, verify them independently."""
import argparse
import gzip
import json
from pathlib import Path
import sys
import os

from qk import canonical, decode, digest, read, require, save, sha
import bridge


def present(folder):
    packet = read(folder/"packet.json")
    predicted = read(folder/"prediction.json")
    sample = read(folder/"capture.json")
    require(bridge.pack(**sample) == packet, "packet not derived from recording")
    require(bridge.replay(packet) == predicted, "stale prediction")
    identity = sample["guest"]["guest"]
    info = read(folder/"resources.json")
    require(digest(canonical(sample["guest"])) == digest(canonical(packet["guest"])), "guest mismatch")
    require(info["capture_bytes"] == len(canonical(sample["guest"])), "capture size")
    require(packet["run"]["config_id"] == digest(canonical(read(folder/"inputs.json"))), "manifest")
    require(packet["schema_sha256"] == sha(folder/"schema.json"), "schema")
    backend = sample["guest"]["storage"]
    functional = predicted["functional"]
    timing = predicted["storage"]
    windows = identity["phase_windows"]
    ledger = dict(input=packet["digest"], run=packet["run"], versions=identity["versions"],
                  host_metrics=info, guest_memtotal_kib=identity["guest_memtotal_kib"],
                  guest_available_endpoints_kib=identity["mem_samples_kib"],
                  image_bytes_at_shutdown=identity["fixture_bytes"], tracefs=identity["tracefs"],
                  phase_host_ns={k:b-a for k,(a,b) in windows.items()}, clocks=packet["clock"],
                  quality=packet["quality"], functional=functional, metadata=backend["metadata"],
                  offset_sectors=backend["offset_sectors"], lost=backend["losses"],
                  observation_scope="NBD acceptance for whole guest lifetime",
                  logical_scope="Linux device snapshots over named phases",
                  member_requests=backend["counts"], client=[], simulated=timing,
                  costs=predicted["costs"], nas_error=None)
    for job in sample["guest"]["services"]:
        o = job["observations"]
        r = o.get("get")
        ledger["client"].append(dict(id=job["id"], provider=o.get("provider"), nfs=job["nfs"],
            nfs_generator_ticks=o.get("nfs_generator_ticks"), loopback_B=o.get("loopback_delta_B"),
            open_handle=o.get("nfs_started_with_open_smb"), observed_overlap=o.get("overlap_observed"),
            negotiated_B=job["negotiated_B"],
            max_request_B=max(r["requests_B"]) if r else None,
            full_reads=r["chunks_B"].count(r["limit_B"]) if r else None,
            short_response_B=r["short_response_B"] if r else None))
    return packet,ledger


def build(root, dest):
    dest.mkdir()
    packets = []
    summary = {}
    for part in ("pair/r1","pair/r2","single","single-off","raid0","raid5","raid1-full"):
        folder = root / part
        packet,summary[part] = present(folder)
        if part.startswith("pair/"):
            packets.append(packet)
            data = (folder/"packet.json").read_bytes()
            # Stable gzip header, no source path or acquisition time.
            with (dest/(folder.name+".json.gz")).open("xb") as out:
                with gzip.GzipFile(filename="", mode="wb", fileobj=out, mtime=0) as f:
                    f.write(data)
    comparison = read(root/"pair/comparison.json")
    require(bridge.compare(*packets) == comparison, "comparison")
    save(dest/"comparison.json",comparison)
    save(dest/"report.json",summary)
    save(dest/"faults.json",read(root/"faults/faults.json"))
    for name in ("catalog","legacy","external","negative","synthetic"):
        save(dest/(name+".json"), decode((root/(name+".json")).read_bytes()))
    manifest = {f.name:sha(f) for f in dest.iterdir() if f.is_file()}
    save(dest/"files.json", manifest)


def verify(dest):
    manifest = read(dest/"files.json")
    require({f.name:sha(f) for f in dest.iterdir() if f.is_file()
             and f.name not in ("files.json","files.sha256")} == manifest, "file inventory")
    packets = []
    summary = read(dest/"report.json")
    for name in ("r1","r2"):
        packet = decode(gzip.decompress((dest/(name+".json.gz")).read_bytes()))
        result = bridge.replay(packet)
        ledger = summary["pair/"+name]
        require(result["input_sha256"] == ledger["input"] and result["functional"] == ledger["functional"]
                and result["storage"] == ledger["simulated"] and result["costs"] == ledger["costs"],
                "inconsistent replay")
        packets.append(packet)
    require(bridge.compare(*packets) == read(dest/"comparison.json"), "inconsistent comparison")
    print("OK",len(packets),"guest packets reproduced from",dest)


if __name__ == "__main__":
    os.umask(0o077)
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("dest", type=Path)
    cli.add_argument("--build-from",type=Path)
    a=cli.parse_args()
    if a.build_from:
        build(a.build_from,a.dest)
    verify(a.dest)
