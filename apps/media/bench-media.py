#!/usr/bin/env python3
"""Compare direct HTTP and ReadyMedia with the same warm files on ARM user QEMU."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import signal
import socket
import sqlite3
import statistics
import struct
import subprocess
import tempfile
import time


MIB = 1024**2
LARGE_OFFSET = 4 * 1024**3 + 1024
LARGE_MARKER = b"Revival 64-bit seek fixture"
TICKS = os.sysconf("SC_CLK_TCK")


def available_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def sample_tree(server):
    pids = [server]
    ticks = rss = children = 0
    for pid in pids:
        proc = Path("/proc") / str(pid)
        try:
            pids.extend(int(value) for value in (proc / f"task/{pid}/children").read_text().split())
            fields = (proc / "stat").read_text().rsplit(")", 1)[1].split()
            ticks += sum(map(int, fields[11:15]))
            rss += int(fields[21]) * os.sysconf("SC_PAGE_SIZE") // 1024
            children += pid != server
        except (FileNotFoundError, ProcessLookupError):
            continue
    return ticks, rss, children


def read_range(port, path, start, size, total, digest=None):
    client = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    ended = start + size - 1
    try:
        client.request("GET", path, headers={"Range": f"bytes={start}-{ended}"})
        reply = client.getresponse()
        assert reply.status == 206, (path, reply.status, reply.read(200))
        expected = f"bytes {start}-{ended}/{total}"
        assert reply.getheader("Content-Range") == expected, (path, reply.getheaders(), expected)
        assert reply.getheader("Content-Length") == str(size), (path, reply.getheaders())
        count = 0
        while chunk := reply.read(256 * 1024):
            count += len(chunk)
            if digest is not None:
                digest.update(chunk)
        assert count == size, (path, count, size)
    finally:
        client.close()


def encode_fixture(work, size):
    media = work / "media"
    media.mkdir()
    seed = work / "sample.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=128x72:rate=5",
                    "-t", "1", "-threads", "1", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", str(seed)], check=True)
    data = seed.read_bytes()
    for name in ("alpha.mp4", "bravo.mp4"):
        with (media / name).open("wb") as file:
            file.write(data)
            file.write(struct.pack(">I4s", size - len(data), b"free"))
            fill = os.urandom(MIB)
            while file.tell() < size:
                file.write(fill[: min(MIB, size - file.tell())])
    with (media / "large.mp4").open("wb") as file:
        file.write(data)
        file.seek(LARGE_OFFSET)
        file.write(LARGE_MARKER)
    for index in range(24):
        (media / f"index-{index:02}.mp4").write_bytes(data)
    return media


def indexed_paths(database):
    try:
        with sqlite3.connect(f"file:{database}?mode=ro", uri=True) as db:
            return {Path(path).name: f"/MediaItems/{index}.mp4" for index, path in db.execute(
                "SELECT ID, PATH FROM DETAILS WHERE MIME LIKE 'video/%'")}
    except sqlite3.Error:
        return {}


def wait_for(process, predicate, logfile, timeout=25):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline and process.poll() is None:
        if result := predicate():
            return result
        time.sleep(0.025)
    raise RuntimeError(f"Server unavailable or fixture incomplete (exit {process.poll()})\n"
                       + logfile.read_text(errors="replace")[-2000:])


def ready(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.1):
            return True
    except OSError:
        return False


def reaped(process, logfile):
    def idle():
        sample = sample_tree(process.pid)
        return sample if not sample[2] else None
    return wait_for(process, idle, logfile)


def readiness(process, port, db, work, media, kind, logfile, launched):
    wait_for(process, lambda: ready(port), logfile)
    before = start = None
    if kind == "minimal":
        scan = work / "engine.pid.scan"
        def revision(expected):
            return scan.exists() and scan.read_text().startswith(expected)
        wait_for(process, lambda: revision("0 idle"), logfile)
        before = reaped(process, logfile)[0]
        start = time.monotonic()
        process.send_signal(signal.SIGUSR2)
        wait_for(process, lambda: revision("1 idle"), logfile)
    def catalog():
        paths = indexed_paths(db / "files.db")
        return paths if len(paths) == len(list(media.iterdir())) else None
    if kind == "direct":
        return {name: "/" + name for name in ("alpha.mp4", "bravo.mp4", "large.mp4")}, None
    paths = wait_for(process, catalog, logfile)
    ticks, rss, _ = reaped(process, logfile)
    complete = time.monotonic()
    return paths, {"files": len(paths), "launch_to_catalog_s": round(complete - launched, 3),
                   "launch_to_catalog_cpu_ms": round(ticks * 1000 / TICKS, 1),
                   "scan_from_signal_s": round(complete - start, 3) if start is not None else None,
                   "scan_from_signal_cpu_ms": round((ticks - before) * 1000 / TICKS, 1) if before is not None else None,
                   "rss_after_kib": rss}


@contextmanager
def server(args, work, media, kind, tracing=False):
    work.mkdir()
    port = available_port()
    db = work / "db"
    db.mkdir()
    config = work / "server.conf"
    engine, sysroot, libraries = getattr(args, kind)
    command = [str(args.qemu), "-cpu", "arm926", "-L", str(sysroot), "-U", "LD_LIBRARY_PATH"]
    if tracing:
        command.append("-strace")
    if libraries:
        command += ["-E", f"LD_LIBRARY_PATH={libraries}"]
    if kind == "direct":
        config.write_text(f'server.document-root = "{media}"\nserver.bind = "127.0.0.1"\n'
                          f'server.port = {port}\nserver.network-backend = "linux-sendfile"\n')
        command += [str(engine), "-D", "-f", str(config)]
    else:
        config.write_text(f"port={port}\nnetwork_interface=lo\nfriendly_name=Revival Media Benchmark\n"
                          f"media_dir=V,{media}\ndb_dir={db}\nlog_dir={work}\n"
                          "inotify=no\nenable_tivo=no\nroot_container=B\nstrict_dlna=no\n")
        command += [str(engine), "-S", "-f", str(config), "-P", str(work / "engine.pid")]
    logfile = work / "server.log"
    with logfile.open("wb") as stream:
        launched = time.monotonic()
        process = subprocess.Popen(command, stdout=stream, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            paths, scan = readiness(process, port, db, work, media, kind, logfile, launched)
            yield process, port, paths, logfile, scan
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait(timeout=5)


def throughput(process, port, paths, logfile, size, repeats, names):
    samples = []
    for _ in range(repeats):
        baseline = reaped(process, logfile)
        resident = baseline[1]
        workers = 0
        with ThreadPoolExecutor(max_workers=len(names)) as clients:
            start = time.monotonic()
            transfers = [clients.submit(read_range, port, paths[name], 0, size, size) for name in names]
            while not all(job.done() for job in transfers):
                _, rss, children = sample_tree(process.pid)
                resident = max(resident, rss)
                workers = max(workers, children)
                time.sleep(0.003)
            for job in transfers:
                job.result()
            wall = time.monotonic() - start
        ticks = reaped(process, logfile)[0] - baseline[0]
        samples.append({"mib_s": round(size * len(names) / MIB / wall, 2),
                        "cpu_ms_per_mib": round(ticks * 1000 / TICKS / (size * len(names) / MIB), 3),
                        "process_tree_rss_peak_kib": resident, "children_observed": workers})
    return {"idle_rss_kib": baseline[1], "repeats": samples,
            "median_mib_s": statistics.median(sample["mib_s"] for sample in samples),
            "median_cpu_ms_per_mib": statistics.median(sample["cpu_ms_per_mib"] for sample in samples)}


def seek(port, paths):
    digest = hashlib.sha256()
    read_range(port, paths["large.mp4"], LARGE_OFFSET, len(LARGE_MARKER),
               LARGE_OFFSET + len(LARGE_MARKER), digest)
    assert digest.digest() == hashlib.sha256(LARGE_MARKER).digest()


def browse_catalog(port):
    service = "urn:schemas-upnp-org:service:ContentDirectory:1"
    body = ('<?xml version="1.0"?>'
            '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body>'
            f'<u:Browse xmlns:u="{service}"><ObjectID>0</ObjectID>'
            '<BrowseFlag>BrowseDirectChildren</BrowseFlag><Filter>*</Filter><StartingIndex>0</StartingIndex>'
            '<RequestedCount>0</RequestedCount><SortCriteria></SortCriteria>'
            '</u:Browse></s:Body></s:Envelope>')
    client = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
    try:
        client.request("POST", "/ctl/ContentDir", body=body,
                       headers={"Content-Type": "text/xml", "SOAPAction": f'"{service}#Browse"'})
        reply = client.getresponse()
        assert reply.status == 200 and b"<Result>" in reply.read()
    finally:
        client.close()


def verify_bytes(port, path, source, total):
    offset, length = 65536, 2 * MIB
    with source.open("rb") as file:
        file.seek(offset)
        expected = hashlib.sha256(file.read(length)).digest()
    digest = hashlib.sha256()
    read_range(port, path, offset, length, total, digest)
    assert digest.digest() == expected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--qemu", type=Path, required=True)
    for kind in ("upstream", "minimal", "direct"):
        parser.add_argument(f"--{kind}", nargs=3, metavar=("BIN", "SYSROOT", "LIBS"),
                            help="Use '-' as LIBS to use the target defaults", required=kind == "minimal")
    parser.add_argument("--file-mib", type=int, default=64)
    parser.add_argument("--repeats", type=int, default=5)
    args = parser.parse_args()
    if not 8 <= args.file_mib <= 256 or not 3 <= args.repeats <= 20:
        parser.error("Use 8–256 MiB files and 3–20 repetitions.")
    for kind in ("upstream", "minimal", "direct"):
        if paths := getattr(args, kind):
            setattr(args, kind, tuple(Path(value).absolute() if value != "-" else None for value in paths))
    args.qemu = args.qemu.absolute()
    report = {}
    with tempfile.TemporaryDirectory(prefix="revival-media-bench-") as directory:
        work = Path(directory)
        size = args.file_mib * MIB
        media = encode_fixture(work, size)
        for kind in ("upstream", "minimal", "direct"):
            if not getattr(args, kind):
                continue
            with server(args, work / kind, media, kind) as (process, port, paths, logfile, scan):
                seek(port, paths)
                verify_bytes(port, paths["alpha.mp4"], media / "alpha.mp4", size)
                report[kind] = {"index": scan, "seek_64bit": True, "range_sha256": True,
                                "executable_sha256": hashlib.sha256(getattr(args, kind)[0].read_bytes()).hexdigest(),
                                "single": throughput(process, port, paths, logfile, size, args.repeats, ("alpha.mp4",)),
                                "concurrent": throughput(process, port, paths, logfile, size, args.repeats,
                                                         ("alpha.mp4", "bravo.mp4"))}
            with server(args, work / f"{kind}-trace", media, kind, True) as (_, port, paths, logfile, _):
                if kind != "direct":
                    before_browse = logfile.stat().st_size
                    browse_catalog(port)
                    trace = logfile.read_bytes()[before_browse:]
                    assert str(media).encode() not in trace, trace
                    report[kind]["browse_without_library_path_calls"] = True
                seek(port, paths)
                read_range(port, paths["alpha.mp4"], 65536, 2 * MIB, size)
                trace = logfile.read_text(errors="replace")
                transfers = re.findall(r"\bsendfile(?:64)?\([^\n]*\)\s*=\s*([1-9][0-9]*)", trace)
                assert transfers, (kind, trace[-2500:])
                report[kind]["sendfile_bytes_traced"] = sum(map(int, transfers))
        print(json.dumps({"environment": "ARM user QEMU, warmed tmpfs on PC, two HTTP clients",
                          "file_mib": args.file_mib, "profiles": report}, indent=2))


if __name__ == "__main__":
    main()
