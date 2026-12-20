# SPDX-License-Identifier: GPL-3.0-or-later
"""Second independent run only. Same payload, allocator and wire contract."""
from pathlib import Path
import json
from hashlib import sha256
from . import check


def plan():
    return dict(schema="mem02-net-dst24-v1", steps=[
        dict(id=f"d{r}-{position}", argv=[arm,"full","56"])
        for r,seq in enumerate(("AB","BA","BA","AB"),1)
        for position,arm in enumerate(("stock" if x=="A" else "direct" for x in seq),1)])


def validate(step,row):
    check.validate(step,row)
    check.require(step in plan()["steps"] and row["blocks_mod64"]==24,"wrong workspace position")
    return True


def generate(folder):
    source = Path(__file__).with_name("probe.c").read_bytes()
    check.require(sha256(source).hexdigest()=="d6a9952e4e2a689fdb3674a155d87e88e166bddeed2d27cd5e2fd170cedaabd3","probe pin")
    text = source.decode().replace("    struct mallinfo2 m0", """    CHECK(bytes == 8388608 && offset_B == 56 && variant != ALIGN32);
    /* Model a pre-existing, live allocation. Never adjust the TX pointer. */
    void *live = malloc(32);
    CHECK(live);
    __asm__ volatile("" : : "r"(live) : "memory");
#ifdef CHECK_HEAP_ONLY
    void *w = allocate_workspace(BATCH+32);
    CHECK(w);
    fprintf(stderr, "%zu\\n", blocks_mod64);
    release_workspace(w);
    free(live);
    drop(&f);
    return blocks_mod64 == 24 ? 0 : 1;
#endif
    struct mallinfo2 m0""")
    text = text.replace("    CHECK(status == SEALED", """    CHECK(blocks_mod64 == 24);
    CHECK(status == SEALED""").replace("    drop(&f);\n    return 0;", "    free(live);\n    drop(&f);\n    return 0;")
    check.require(text.count("free(live)")==2,"lifetime")
    (folder/"dst24.c").write_text(text)
    (folder/"plan.json").write_text(json.dumps(plan(),indent=2)+"\n")


if __name__=="__main__":
    import sys
    generate(Path(sys.argv[1]))
