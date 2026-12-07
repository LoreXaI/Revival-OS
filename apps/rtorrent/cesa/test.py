#!/usr/bin/env python3
"""Check only the local ARM builds. Both variants use the real rTorrent queue."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
from pathlib import Path
import re
import runpy
import tempfile
import time


HASH_FIXTURE = runpy.run_path(str(Path(__file__).resolve().parents[3] / "buildroot/full-system/test-rtorrent-hash.py"))
COUNTERS = re.compile(r"^revival-cesa (.+)$", re.MULTILINE)


def deterministic_files(lengths):
    return tuple(hashlib.shake_256(f"Revival CESA fixture {index}".encode()).digest(length)
                 for index, length in enumerate(lengths))


def run_case(args, work, name, files, expected, digests, counters, *, hardware=False,
             fault=None, enabled=True, verify=False, piece_size=256 * 1024, resume=False):
    variant = args.hardware if hardware else args.fixture
    target = args.target
    command = [args.qemu, "-cpu", "arm926", "-L", target, "-U", "LD_PRELOAD", "-U", "LD_LIBRARY_PATH",
               "-U", "REVIVAL_TEST_CESA_FAULT", "-E", f"REVIVAL_LIBTORRENT_CESA={int(enabled)}",
               "-E", "REVIVAL_LIBTORRENT_CESA_STATS=1", "-E", f"REVIVAL_LIBTORRENT_CESA_VERIFY={int(verify)}"]
    if fault:
        command += ["-E", "REVIVAL_TEST_CESA_FAULT=" + fault]
    command += [target / "lib/ld-linux.so.3", "--inhibit-rpath", "", "--library-path",
                f"{variant}:{target}/usr/lib:{target}/lib", target / "usr/bin/rtorrent",
                "-n", "-b", "127.0.0.1", "-O", "import=fixture.rc"]
    started = time.monotonic()
    accepted = HASH_FIXTURE["verify_client"](command, work, files, expected, digests, piece_size=piece_size, resume=resume)
    end = time.monotonic()
    lines = COUNTERS.findall((work / "process.log").read_text())
    if len(lines) != 1:
        raise ValueError(f"{name}: exact candidate counters missing: {lines}")
    observed = dict((key, int(value)) for key, value in (entry.split("=") for entry in lines[0].split()))
    if observed != counters:
        raise ValueError(f"{name}: expected {counters}, got {observed}")
    print(f"PASS {name}: {accepted}/{len(expected)} accepted, {lines[0]}", flush=True)
    return started, end


def tally(attempts=0, successes=0, fallback=0, small=0, unavailable=0, mismatches=0):
    return dict(attempts=attempts, successes=successes, software_fallback=fallback, software_small=small,
                unavailable=unavailable, mismatches=mismatches)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("target", "qemu", "hardware", "fixture"):
        parser.add_argument(field, type=lambda value: Path(value).resolve(strict=True))
    args = parser.parse_args()
    if args.hardware == args.fixture:
        raise SystemExit("hardware and fault-enabled fixture libraries must be separate")

    files = deterministic_files(HASH_FIXTURE["FILE_SIZES"])
    expected = HASH_FIXTURE["piece_digests"](b"".join(files))
    damaged = list(files)
    damaged[2] = bytes([files[2][0] ^ 1]) + files[2][1:]
    corrupt = HASH_FIXTURE["piece_digests"](b"".join(damaged))
    pieces = len(expected)
    if [i for i in range(pieces) if expected[i] != corrupt[i]] != [0]:
        raise ValueError("damage must be confined to the first piece that crosses file boundaries")

    with tempfile.TemporaryDirectory(prefix="revival-cesa-arm-client-") as directory:
        top = Path(directory)

        def case(name, counters, **options):
            path = top / name
            path.mkdir()
            inputs, digests = (damaged, corrupt) if name == "corrupt" else (files, expected)
            return run_case(args, path, name, inputs, expected, digests, counters, **options)

        with ThreadPoolExecutor(max_workers=3) as pool:
            concurrent = [pool.submit(case, name, tally(pieces, pieces)) for name in ("concurrent-a", "concurrent-b")]
            unchanged = [pool.submit(case, "disabled", tally(), hardware=True, enabled=False),
                         pool.submit(case, "hardware-driver-absent", tally(fallback=pieces, unavailable=pieces), hardware=True),
                         pool.submit(case, "fixture-bind-error", tally(fallback=pieces, unavailable=pieces), fault="bind-error"),
                         pool.submit(case, "corrupt", tally(pieces, pieces))]
            for fault in ("accept-error", "short-input", "send-error", "final-error", "read-error", "short-output"):
                unchanged.append(pool.submit(case, fault, tally(pieces, pieces - 1, 1), fault=fault))
            unchanged.append(pool.submit(case, "wrong-digest", tally(pieces, pieces, mismatches=1),
                                         fault="wrong-digest", verify=True))
            interval_a, interval_b = [job.result() for job in concurrent]
            if max(interval_a[0], interval_b[0]) >= min(interval_a[1], interval_b[1]):
                raise ValueError("independent operation streams did not overlap")
            for job in unchanged:
                job.result()

        sample_size = 64 * 1024
        sample = deterministic_files((16381, 0, 32771, 4 * sample_size + 17))
        sample_digests = HASH_FIXTURE["piece_digests"](b"".join(sample), sample_size)
        path = top / "threshold"
        path.mkdir()
        threshold = tally(attempts=4, successes=4, small=1)
        run_case(args, path, "64-KiB-threshold", sample, sample_digests, sample_digests, threshold,
                 piece_size=sample_size)
        run_case(args, path, "resume-forced-recheck", sample, sample_digests, sample_digests, threshold,
                 piece_size=sample_size, resume=True)


if __name__ == "__main__":
    main()
