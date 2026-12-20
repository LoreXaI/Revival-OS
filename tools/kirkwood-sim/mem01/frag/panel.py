"""Synthetic differential. Run python3 -B -m frag.panel from mem01."""
import json
from model import simulate as whole
from . import simulate


def traces():
    for name in ("ack", "data", "odd-mixed", "pair", "alternate"):
        batches = []
        for poll in range(12):
            packets = []
            n = (17, 31, 63)[poll%3] if name == "odd-mixed" else 64
            for i in range(n):
                size, delay = 64, 0
                if name == "data":
                    size = 1514
                elif name == "odd-mixed":
                    size = 64 if i%3 else 1514
                    delay = (0, 50, 900, 15000)[(poll+i)%4]
                elif name in ("pair", "alternate"):
                    # Equal offered traffic and hold distributions. Pair the late heads
                    # or place a late and an immediate head on every page.
                    delay = 4200 if (i%4 < 2 if name=="pair" else i%2 == 0) else 0
                packets.append((size, delay*1000, False, name == "odd-mixed" and i%7 == 0))
            batches.append((poll*1_000_000, packets))
        yield name, batches


def panel():
    for name, batches in traces():
        for variant in ("R2", "R3", "R4", "R4C"):
            split = variant.startswith("R4")
            r = (simulate if split else whole)(batches, variant, 64, horizon_ns=12_000_000,
                                               copybreak=128 if variant in ("R3", "R4C") else 0)
            op = {k:v+r["after"][k] for k, v in r["counts"].items()}
            if op["failures"] or op["drops"] or not r["drained"]:
                raise RuntimeError("unequal packet service")
            l = r["little"]
            yield dict(case=name, variant=variant, packets=op["packets"], copies=op["copies"],
                       init_map=r["init"]["map"], map=op["map"], unmap=op["unmap"],
                       cpu_sync_B=op["sync_cpu"]*(2048 if split else 1536),
                       dev_sync_B=op["sync_dev"]*(4096 if split else 1536),
                       atomic_sub=op.get("pp_atomic_sub", 0), peak_pages=r["peak_pages"],
                       peak_B=r["peak_bytes"], residual_pages=r["rest_pages"],
                       pool_head_ns=l["pool_hold_ns"],
                       unique_stack_page_ns=(l["unique_page_area_ns"]+l["unique_page_tail_ns"]
                                             if split else l["pool_hold_ns"]))


if __name__ == "__main__":
    print(json.dumps(dict(origin="synthetic", capacity=64, ring=128, rows=list(panel())),
                     sort_keys=True, indent=2))
