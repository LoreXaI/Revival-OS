"""Plan both directions on a regular sparse copy. No block device or signing."""
import argparse
import errno
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess as sp
import sys
import tempfile

PLANNER = Path(__file__).resolve().parents[3]/"buildroot/full-system/usb-release-update.py"
RELEASE = "6.12.119-lcd-lab-revival-direct-services"
tools = runpy.run_path(str(PLANNER))


def plan(disk, old, new, directory):
    directory.mkdir()
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        tmp = Path(tmp)
        for src, name in [(old, "rollback.ext4"), (new, "candidate.ext4")]:
            with tools["regular"](src) as f, (tmp/name).open("xb") as g:
                if os.fstat(f.fileno()).st_size != 128 << 20:
                    raise ValueError("wrong root size")
                shutil.copyfileobj(f, g)
        manifest = sp.check_output([sys.executable, PLANNER, "plan", tmp, disk,
                                    "--kernel-release", RELEASE])
        with (directory/"plan.json").open("xb") as f:
            f.write(manifest)
        return json.loads(manifest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("before","old","new","work"):
        parser.add_argument(name, type=Path)
    a = parser.parse_args()
    a.work.mkdir()
    after = a.work/"after.raw"
    with tools["regular"](a.before) as src:
        first = plan(a.before, a.old, a.new, a.work/"forward")
        p = first["layout"]["p1"]
        # Only a new private scratch file is opened for writing.
        with after.open("xb") as target, tools["regular"](a.new) as candidate:
            size = os.fstat(src.fileno()).st_size
            target.truncate(size)
            offset = 0
            while offset < size:
                try:
                    start = os.lseek(src.fileno(), offset, os.SEEK_DATA)
                except OSError as err:
                    if err.errno == errno.ENXIO:
                        break
                    raise
                end = os.lseek(src.fileno(), start, os.SEEK_HOLE)
                target.seek(start)
                for pos in range(start, end, 1 << 20):
                    target.write(os.pread(src.fileno(), min(end-pos, 1 << 20), pos))
                offset = end
            target.seek(p["offset"])
            shutil.copyfileobj(candidate,target)
        reverse = plan(after, a.new, a.old, a.work/"reverse")
        if first["layout"] != reverse["layout"] or first["images"]["rollback"] != reverse["images"]["candidate"]:
            raise ValueError("layout or incumbent changed")
        with tools["regular"](after) as dst:
            tools["check_readback"](src,dst,first,"candidate")
            tools["check_readback"](dst,src,reverse,"candidate")
    print("Both private plans verified including p1, p2 and GPT. No signature or device I/O.")
    for name in ("forward","reverse"):
        print(name,hashlib.sha256((a.work/name/"plan.json").read_bytes()).hexdigest())


if __name__ == "__main__":
    os.umask(0o077)
    main()
