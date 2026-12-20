# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a single disposable executable with original C2 and a capped copy."""
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
LAB = HERE.parents[2] / "kirkwood-sim"
sys.path.insert(0, str(LAB))

from adapters import eth_reference as ref


def once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"source drift around {old!r}")
    return text.replace(old, new)


def capped(text):
    """Keep the loop, order and all low-level calls in the original poll."""
    text = once(text, "mv643xx_eth_poll(struct napi_struct *napi, int budget)",
                "credit_poll(struct napi_struct *napi, int caller, int tx, int rx, int refill)")
    text = once(text, "enum { TX_CREDIT = 64, TX_QUANTUM = 16, REFILL_CREDIT = 64 };",
                "enum { TX_QUANTUM = 16 };\n\tint budget = min(caller, rx);")
    text = once(text, "int refill_left = REFILL_CREDIT;\n\tint tx_left = TX_CREDIT;",
                "int refill_left = refill;\n\tint tx_left = tx;")
    text = once(text, "return budget;", "return caller;")
    return once(text, "return work_done;", "return work_done == budget ? caller : work_done;")


def compile_host(tmp, tree, repo):
    eth = ref.materialize(tmp, repo, tree)
    api, sources = ref.extract(eth, tree, tmp)
    api["prepare_headers"](sources["c2"], tmp)
    ops = tmp / "ops.h"
    text = ops.read_text()
    poll = api["section"](text, "static int mv643xx_eth_poll(", "static inline void oom_timer_wrapper(")
    tested = capped(poll)
    ops.write_text(text + "\n" + tested)
    # No arguments retains K5's unmodified input format and whole main body.
    src = (ref.HERE / "eth_probe.c").read_text()
    source = tmp / "probe.c"
    source.write_text(once(src, "int main(void)\n{",
                           '#include "callbacks.h"\nint main(int argc, char **argv)\n{\n'
                           '    if (argc > 1) return credit_cases();'))
    binary = tmp / "probe"
    subprocess.run([*api["CC"], "-I", tmp, "-I", eth / "c2", "-I", HERE, source, "-o", binary],
                   check=True)
    return binary, dict(c2=ref.fingerprint(sources["c2"].encode()),
                        original_poll=ref.fingerprint(poll.encode()),
                        host_variant=ref.fingerprint(tested.encode()))


def execute(binary, data, *, legacy=False):
    cmd = [binary] if legacy else [binary, "ml02"]
    return subprocess.check_output(cmd, input=ref.encode(data), timeout=30,
                                   env=dict(os.environ, ASAN_OPTIONS="detect_leaks=0"))
