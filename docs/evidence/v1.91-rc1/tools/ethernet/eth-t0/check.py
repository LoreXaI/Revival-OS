"""Differential replay of C2, T0 and optional C0 on the pinned r4 tree."""
import argparse
from pathlib import Path
import runpy
import subprocess
import tempfile

from arm import T0, verify
from decode import decode

HERE = Path(__file__).resolve().parent
C0 = runpy.run_path(str(HERE.parent/"c0/check.py"))
API = C0["API"]
C2 = C0["C2"]
PATCH = API["PATCH"].with_name("t0-mv643xx-c2-poll-time.patch")
change = C0["replace_once"]


def run(tmp, name, source, *defines):
    source = change(source, "struct net_device {", "struct net_device { int ifindex;")
    path = tmp/(name+".c")
    path.write_text(change(source, "typedef uint64_t u64;", "typedef unsigned long long u64;"))
    binary = tmp/name
    subprocess.run([*API["CC"], "-Wno-unused-function", "-I", HERE, "-I", tmp,
                    *["-D"+d for d in defines], path, "-o", binary], check=True)
    return subprocess.check_output([binary], timeout=30)


def orion(tmp, source):
    for name, body in API["propagation"]["extract"](source, True).items():
        (tmp/name).write_text(body)
    main = (API["IRQ"]/"propagation.c").read_text()
    main = change(main, '#include "driver.h"', '#include "t0-host.h"\n#include "driver.h"\n#undef writel')
    main = change(main, "int main(void)\n{", 'int main(void)\n{\n    t0_ifindex=dev.ifindex=2; assert(!t0_ops.set("1", NULL));')
    main = change(main, "port = (struct mv643xx_eth_private) {",
                  "port = (struct mv643xx_eth_private) { .base=fake_base, .dev=&dev,")
    return run(tmp, "irq", main, "STAGE_R4", T0).decode()


def ring_host():
    # Preserve the sequence and values, including non-cause register accesses.
    host = C0["make_host"]()
    host = change(host, "static u32 rd(int a) {", "static bool record_mmio;\nstatic u32 rd(int a) {")
    host = change(host, "    return reg[a] |", "    u32 value = reg[a] |")
    host = change(host, "\n}\n\nstatic void wr(int a, u32 v) {", """
    if (record_mmio) printf("R%d=%u ", a, value);
    return value;
}

static void wr(int a, u32 v) {
    if (record_mmio) printf("W%d=%u ", a, v);""")
    return change(host, "    fails=fail_at;", "    record_mmio=true;\n    fails=fail_at;")


def ring(tmp, source, enabled):
    C2["prepare_headers"](source, tmp)
    hooks = API["section"](source, "static const char mv643xx_c0_names",
                           "\n#endif\n\n/* rxq/txq") if enabled else ""
    (tmp/"c0.h").write_text(hooks)
    host = ring_host()
    host = change(host, '#include "ops.h"', '#include "t0-host.h"\n#include "ops.h"')
    host = change(host, "p.dev = &dev;", "p.dev = &dev; p.base = fake_base; dev.ifindex=2;")
    host = change(host, "    reset();", """    reset();
    assert(!t0_ops.set("1",NULL));""")
    host = change(host, "    printf(\"%d %d", """    assert(!t0_ops.set("0",NULL));
    assert(!t0_pending && !t0_lost && t0_used==(unsigned)polls);
    printf("%d %d""")
    host = change(host, "    assert(ret>=0", """    const struct t0_sample *sample=&t0_slots[polls-1];
    assert(sample->budget==(unsigned)budget && sample->links==(unsigned)initial);
    assert(sample->tx==(unsigned)(txdone-tx_start) && sample->rx==(unsigned)(dev.stats.rx_packets-rx_start));
    assert(sample->refill==(unsigned)(refs-ref_start) && sample->failed==!!p.oom && sample->pair==1);
    assert(!!sample->write==(ret<budget) && !!sample->accepted==(ret<budget));
    if (ret<budget) assert(sample->request<sample->result && sample->result<sample->write && sample->write<sample->tail);
    assert(ret>=0""")
    host = change(host, "int main(void)\n{", (HERE/"controls.c").read_text() +
                  "\nint main(void)\n{\n    controls();")
    result = run(tmp, "ring", host, "C1", "C2", T0, *([C0["CONFIG"]] if enabled else []))
    capture = result.splitlines(keepends=True)
    zero, refused = decode(b"".join(capture[:3]).decode())
    assert zero["no_rearm"] == "zero" and refused["complete_done"] is False
    assert refused["reads"][0]["ext_raw"] == 1 and refused["entry_to_rearm_ns"] > 0
    return b"".join(capture[3:])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tree", type=Path)
    parser.add_argument("--lcd-build", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        tmp = Path(work)
        _, _, c2 = C2["apply_c2"](args.tree.resolve(), tmp)
        API["write_core"](args.tree, tmp)
        base = tmp/API["DRIVER"]
        base.write_text(C0["overlay"](c2, "c2"))
        original = tmp/"source"/base.name
        original.parent.mkdir()
        original.write_bytes(base.read_bytes())
        subprocess.run(["patch", "--fuzz=0", "--forward", "--batch", "-p1", "-i", PATCH],
                       cwd=tmp, check=True)
        src = base.read_text()
        if API["run_orion"](c2, tmp) != orion(tmp, src):
            raise ValueError("Orion trace differs")
        print("1750 IRQ rows identical")
        (tmp/"host.c").write_text(ring_host())
        expected = C0["trace"](tmp, "c2", c2, False)
        for enabled in (False, True):
            if ring(tmp, src, enabled) != expected or len(expected.splitlines()) != 2688:
                raise ValueError("ring output differs")
            print("2688 ring trials identical, C0", enabled)
        if args.lcd_build:
            verify(tmp, args.lcd_build.resolve(), original, base)


if __name__ == "__main__":
    main()
