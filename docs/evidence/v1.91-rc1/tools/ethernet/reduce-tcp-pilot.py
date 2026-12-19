"""Reduce one private SMB lab window to relative, identity-free TCP evidence."""
import argparse
import csv
import json
from pathlib import Path


FIELDS = ("write_queue", "notsent", "sent", "acked", "received", "retrans_bytes", "retrans_segments")
MIB = 2**20


def samples(path, begin_us, end_us, offset_min=0, offset_max=0):
    record = []
    time_us = None
    with path.open() as stream:
        for type_, *fields in csv.reader(stream):
            if type_ == "sample":
                time_us = int(fields[0])
            elif type_ == "tcp" and begin_us < time_us + offset_min <= time_us + offset_max < end_us:
                token, *values = fields
                value = dict(zip(FIELDS, map(int, values), strict=True))
                value["time_min_us_from_gap"] = time_us + offset_min - begin_us
                value["time_max_us_from_gap"] = time_us + offset_max - begin_us
                record.append((token, value))
    if len(record) < 2 or len({token for token, _ in record}) != 1:
        raise ValueError(f"{path.name}: need at least two samples of the same socket inside the gap")
    return [value for _, value in record]


def delta(track, name):
    return track[-1][name] - track[0][name]


def report(folder, trace=False):
    lines = (folder / "phases.jsonl").read_text().splitlines()
    if len(lines) != 1:
        raise ValueError("the reducer expects one reference window")
    phase = json.loads(lines[0])
    smb = phase["smb"]
    if phase["status"] != "observed" or smb["status"] != "bench_cutoff" or not smb["digest_match"]:
        raise ValueError("incomplete or unverified reference")
    origin_us = round((phase["start"] + phase["seconds"] - smb["duration_s"]) * 1e6)
    points = [0, *(round(t * 1e6) for t, _ in smb["progress"]), round(smb["duration_s"] * 1e6)]
    low, high = max(zip(points, points[1:]), key=lambda pair: pair[1] - pair[0])
    begin_us, end_us = origin_us + low, origin_us + high
    offsets = [(middle - rtt // 2, middle + (rtt + 1) // 2)
               for rtt, middle in json.loads((folder / "tcp-clocks.json").read_text())]
    min_offset = max(x[0] for x in offsets)
    max_offset = min(x[1] for x in offsets)
    if min_offset > max_offset:
        raise ValueError("incompatible clock bounds")
    server = samples(folder / "tcp-nas.csv", begin_us, end_us, min_offset, max_offset)
    client = samples(folder / "tcp-client.csv", begin_us, end_us)
    if trace:
        return {"client": client, "server": server}
    nfs_bytes = sum(MIB for _, end, _ in phase["nfs"]["progress"]
                    if begin_us < round(end * 1e6) <= end_us)
    return {
        "window_s": phase["seconds"],
        "md_read_sectors": phase["md_read_sectors"],
        "fixture_pages_before": {key: value["resident"] for key, value in phase["cache_before"].items()},
        "fixture_pages_after": {key: value["resident"] for key, value in phase["cache_after"].items()},
        "smb_MiB_s": phase["smb_mib_s"],
        "nfs_MiB_s": phase["nfs_mib_s"],
        "relative_gap_s": [low / 1e6, high / 1e6],
        "gap_duration_s": (high - low) / 1e6,
        "clock_offset_range_us": max_offset - min_offset,
        "gap_nfs_MiB": nfs_bytes / MIB,
        "client_tcp_samples": len(client),
        "server_tcp_samples": len(server),
        "client_tcp_received_delta": delta(client, "received"),
        "server_tcp_acked_delta": delta(server, "acked"),
        "server_tcp_sent_delta": delta(server, "sent"),
        "server_tcp_retrans_bytes_delta": delta(server, "retrans_bytes"),
        "server_tcp_retrans_segments_delta": delta(server, "retrans_segments"),
        "server_tcp_max_notsent_bytes": max(value["notsent"] for value in server),
        "server_tcp_max_write_queue_bytes": max(value["write_queue"] for value in server),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--trace", action="store_true", help="export anonymous samples inside the gap")
    args = parser.parse_args()
    print(json.dumps(report(args.run, args.trace), indent=2))
