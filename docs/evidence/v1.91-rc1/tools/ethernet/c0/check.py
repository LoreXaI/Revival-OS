#!/usr/bin/env python3
"""Exercise the C0 overlay on stock, C1 and C2 using only temporary files."""
import argparse
import hashlib
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

from overlay import CONFIG, HASHES, overlay, replace_once

HERE = Path(__file__).resolve().parent
C1 = HERE.parent/"c1"
C2 = runpy.run_path(str(HERE.parent/"c2/check.py"))
API = C2["BASE"]
DRIVER = API["DRIVER"].name
section = API["section"]

PRE = r"""
typedef uint64_t u64;
#define ETH_GSTRING_LEN 32
#define ARRAY_SIZE(x) (sizeof(x)/sizeof(x[0]))
#define static_assert _Static_assert
#define spin_lock_irqsave(lock,flags) do { assert(!(*(lock))++); flags=0; } while(0)
#define spin_unlock_irqrestore(lock,flags) do { assert((*(lock))--==1); assert(!flags); } while(0)
"""


def make_host():
    # Keep C1's real helpers, synthetic descriptor rings and NAPI core.
    host = (C1/"credit.c").read_text().split("#ifndef TEST_TX_CREDIT")[0]
    host = replace_once(host, '#include "types.h"', PRE+'\n#include "types.h"')
    host = replace_once(host, " + refs - ref_start + initial",
                        " + (C2 ? 0 : refs - ref_start) + initial")
    host = replace_once(host, "++alloc_attempts, fails ? NULL",
                        "++alloc_attempts, (int)alloc_attempts==fails ? NULL")
    host = replace_once(host, '#include "ops.h"', '#include "c0.h"\n#include "ops.h"')
    return host+(HERE/"poll.c").read_text()


def trace(tmp, variant, source, enabled):
    # The same ring setup is used for stock and both credit experiments.
    C2["prepare_headers"](source, tmp)
    hooks = section(source, "static const char mv643xx_c0_names",
                    "\n#endif\n\n/* rxq/txq") if enabled else ""
    (tmp/"c0.h").write_text(hooks)
    flags = ["-Wno-unused-function", f"-DC1={int(variant!='r4')}", f"-DC2={int(variant=='c2')}"]
    if enabled:
        flags.append("-D"+CONFIG+"=1")
    binary = tmp/"run"
    subprocess.run([*API["CC"], *flags, "-I", tmp, tmp/"host.c", "-o", binary], check=True)
    return subprocess.check_output([binary], timeout=30)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tree", type=Path, help="stock r4 Linux 6.12.119 tree")
    parser.add_argument("--lcd-build", type=Path, help="trusted LCD kernel build directory")
    parser.add_argument("--netpoll-build", type=Path, help="trusted NETPOLL kernel build directory")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        tmp = Path(work)
        originals = C2["apply_c2"](args.tree.resolve(), tmp)
        API["write_core"](args.tree, tmp)
        (tmp/"host.c").write_text(make_host())
        for variant, source in zip(("r4", "c1", "c2"), originals, strict=True):
            if hashlib.sha256(source.encode()).hexdigest() != HASHES[variant]:
                raise ValueError(f"{variant}: source hash mismatch")
            generated = overlay(source, variant)
            for path, body in [(tmp/"original"/variant, source), (tmp/variant, generated)]:
                path.mkdir(parents=True)
                (path/DRIVER).write_text(body)
            original = trace(tmp, variant, source, False)
            recorded = trace(tmp, variant, generated, True)
            if original != recorded or len(recorded.splitlines()) != 2688:
                raise ValueError(f"{variant}: changed progress, MMIO or completions")
            print(variant, "2688 cases, equal trace", hashlib.sha256(recorded).hexdigest(),
                  flush=True)
        for script in ("test_overlay.py", "ethtool_check.py"):
            subprocess.run([sys.executable, "-B", HERE/script], cwd=tmp, check=True)
        for netpoll, build in enumerate((args.lcd_build, args.netpoll_build)):
            if build:
                from verify_arm import verify_all
                verify_all(tmp, build.resolve(), bool(netpoll))


if __name__ == "__main__":
    main()
