"""DIAG v3. Pure counterexamples, optionally cross-checked against kit2."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess


def check(ok, label):
    if not ok:
        raise ValueError(label)


def cpu_end(count, first=True, last=True, error=False, size=1536,
            dma_offset=0, cpu_offset=0):
    # Exclusive upper bound relative to the original mapping, before reserve(2).
    skip = (20 <= count <= 1024 and first and last and not error and
            size == 1536 and (dma_offset | cpu_offset) % 32 == 0)
    return (count + 31) & ~31 if skip else size


def receive():
    for kwargs in (dict(first=False), dict(last=False), dict(error=True),
                   dict(dma_offset=1), dict(cpu_offset=2), dict(size=1504)):
        check(cpu_end(96, **kwargs) == kwargs.get("size", 1536), kwargs)
    for count in (0, 19, 1025, 1537, 65535):
        check(cpu_end(count) == 1536, count)
    for count in range(20, 1025):
        check(count <= cpu_end(count) < count + 32, count)
    # IPv4 and TCP headers without options. Two consecutive data SKBs.
    # Head is linear, uncloned and readable. Neither buffer uses page_pool.
    count = 2 + 14 + 20 + 20 + 36 + 4
    tail, append = count - 4, 64
    check(append <= 1536 - tail, "tailroom")
    cpu = cpu_end(count)
    touched = set(range(tail, tail + append))
    check(touched <= set(range(1536)), "full unmap control")
    check(touched - set(range(cpu)) == set(range(96, 156)), "short sync")
    check(not (set(range(tail, tail+4)) - set(range(cpu))), "FCS only")
    check(cpu_end(95) == cpu_end(96) == 96 < cpu_end(97), "cache edge")
    return dict(byte_cnt=count, sync_end=cpu, append_begin=tail,
                append_end=tail+append, outside_cpu_proof_B=len(touched - set(range(cpu))),
                unrecovered_mapping_B=1536-cpu, silicon_corruption="unknown")


def collect():
    # Synthetic one-queue IRQ. RX, END and EXT are independent. EXT-only
    # never entered the original MAIN acknowledgement branch.
    saved, cases = 0, 0
    for main in range(1, 8):
        rx, end, ext = main & 1, (main >> 1) & 1, (main >> 2) & 1
        for command in range(256):
            sample = command if end else (0xffffffff if rx else 0)
            check(end & ~command == end & ~sample, "END")
            if rx and not end:
                check(sample > 255, "ambiguous command")
                saved += 1
            cases += 1
    # Adversarial timing only. W0C initially pending for an RX cause.
    # Insert another RX after service of the first frame and before next
    # cause read. Late ACK may merge both bits. This is a risk witness,
    # not a model of further RX ring polling or lost frames on Kirkwood.
    def pending(readback, posted, replacement=False):
        rx_bit = 1
        pending_ack = True
        if not posted or readback or replacement:
            rx_bit &= ~1
            pending_ack = False
        rx_bit |= 1  # second arrival
        # Early ACK clears only the first notification. A late one
        # reaches the device after the second assertion of the same bit.
        if pending_ack:
            rx_bit &= ~1
        return rx_bit
    check(pending(True, True) == pending(False, False) == 1, "control")
    check(pending(False, True) == 0, "delayed ACK")
    check(pending(False, True, True) == 1, "observer")
    return dict(mask_cases=cases, skipped=saved, posted_hypothesis=dict(
        REF=pending(True, True), guard=pending(False, True),
        guard_with_draining_probe=pending(False, True, True)))


def verify_target(target, objdump):
    pins = Path(__file__).with_name("v2.sha256").read_text().splitlines()
    for line in pins:
        digest, rel = line.split()
        check(hashlib.sha256((target / rel).read_bytes()).hexdigest() == digest, rel)
    if objdump:
        sites = {
            "drivers/net/ethernet/marvell/mv643xx_eth": {
                "d98": "str", "d9c": "ldr", "e68": "phy01_put",
                "2954": "dma_map_single_attrs", "3098": "dma_unmap_page_attrs",
                "374c": "dma_unmap_page_attrs"},
            "net/ipv4/tcp_input": {"32b0": "skb_try_coalesce"},
            "net/core/skbuff": {"3890": "skb_put", "38a4": "skb_copy_bits"},
            "kernel/dma/mapping": {"f94": "tst", "f98": "bne",
                                   "fbc": "arch_sync_dma_for_cpu"},
            "kernel/phy01": {"5e8": "ktime_get"},
        }
        for obj, points in sites.items():
            text = subprocess.check_output(
                [objdump, "-dr", str(target / "obj" / (obj + ".o"))], text=True)
            for address, name in points.items():
                check(re.search(r"^\s*" + address + ":.*" + name, text, re.M),
                      (obj, address, name))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", type=Path)
    parser.add_argument("--objdump")
    args = parser.parse_args()
    if args.objdump and not args.target:
        parser.error("--objdump requires --target")
    if args.target:
        verify_target(args.target, args.objdump)
    print(json.dumps({"dma": receive(), "guard": collect()}, sort_keys=True, indent=2))
