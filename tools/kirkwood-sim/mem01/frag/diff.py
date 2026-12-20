"""Differential replay against three native frag paths and the exact unref helper."""
from hashlib import sha256
from pathlib import Path
from random import Random
import json
import subprocess
import sys
import tempfile

from .split import Split


def run(kernel):
    core = (kernel/"net/core/page_pool.c").read_text()
    helper = (kernel/"include/net/page_pool/helpers.h").read_text()
    assert "#define BIAS_MAX\t(LONG_MAX >> 1)" in core
    unref = helper[helper.index("static inline long page_pool_unref_netmem("):
                   helper.index("static inline long page_pool_unref_page(")]
    frag = core[core.index("static netmem_ref page_pool_drain_frag("):
                core.index("EXPORT_SYMBOL(page_pool_alloc_frag_netmem)")]
    src = (Path(__file__).with_name("linux.c.in").read_text()
           .replace("/*UNREF*/", unref).replace("/*FRAG*/", frag))
    q = Split("R2", 512, 128, 0, True, None, False, False, 1, 0, 0, 0, 0, 3)
    ids, held, inputs, rows = {}, {}, [], []
    def step(op):
        inputs.append(op)
        offset = 0
        if not op:
            b = q.get()
            held[q.c["fragment_get"]] = b
            pair = b.pair
            offset = b.offset
        elif op > 0:
            b = held.pop(op)
            pair = b.pair
            b.where, b.refs = "cpu", 0
            q.put(b, False)
        else:
            pair = q.biased
            q.release_bias(closing=True)
        page = ids.setdefault(pair.page, len(ids)+1)
        rows.append((page, offset, q.c["map"], pair.refs, q.biased.slots if q.biased else 0,
                     q.c["sync_dev"], q.c["pp_atomic_sub"], q.ready.count))

    # Fast reset, then old unbiassed users overlapping a new pair.
    for op in (0, 1, 0, 2, 0, 0, 0, 4, 3):
        step(op)
    rng = Random(260014)
    while q.c["fragment_get"] < 501:
        step(rng.choice(list(held)) if held and rng.randrange(100) < 48 else 0)
    while held:
        step(rng.choice(list(held)))
    step(-1)
    if q.c["bias_recycle"] < 1 or q.c["last_return"] < 1:
        raise RuntimeError("uncovered path")
    q.shutdown()
    with tempfile.TemporaryDirectory() as d:
        path = Path(d)/"diff"
        subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-O1",
                        "-fno-omit-frame-pointer", "-no-pie", "-fsanitize=address,undefined",
                        "-fno-sanitize-recover=all", "-x", "c", "-", "-o", str(path)],
                       input=src.encode(), check=True)
        data = subprocess.check_output([path], input="".join(f"{i}\n" for i in inputs).encode(),
                                       timeout=10)
    for i, (line, expected) in enumerate(zip(data.splitlines(), rows, strict=True)):
        got = tuple(map(int, line.split()))
        if got != expected:
            raise RuntimeError(f"event {i} C {got} model {expected}")
    return dict(seed=260014, snapshots=len(rows), fields=len(rows[0]),
                source_sha256=sha256(src.encode()).hexdigest(),
                output_sha256=sha256(data).hexdigest())


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1])), sort_keys=True, indent=2))
