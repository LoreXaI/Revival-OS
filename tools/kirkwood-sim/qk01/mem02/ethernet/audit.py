# SPDX-License-Identifier: GPL-3.0-or-later
"""MEM-02 H3. Verify receipt extracts and exercise the two distinct TX size tests."""
import argparse
from hashlib import sha256
import json
from pathlib import Path


RX_MANIFEST = "62b361c2183f2065d3389bb1971a80ad2e448c8032ff6fd415aed5914a6a9182"
DRIVER = "1898d6741ad3be5a6d1d08d7750cec2e9ea6f0c15a7a70fe94de29a90bcb86dd"
KERNEL = {
    "notes": "9ce679ae4df0c0a17b2d8946589cc843e12a625c8c52ed77a16dbae2bb9fd7b7",
    ".config": "e6f1dd0846f208efe38330dc95c6bc0ce3b46c450e68a847b108ae424d547d06",
    "vmlinux": "ec2f5d6983d8de5e98781f36a6aaf41779b12edddd6b4fb4e45cbab861d3e8f4",
    "mv643xx_eth.o": "ec2da70490dd3e97508f5230b799f371b9983ebf0ff86177cd1e7cedab1edc49",
}
# Global MAC bins from the signed-off physical RXFUNC windows, with no flow attribution.
BINS = ("64", "65_to_127", "128_to_255", "256_to_511", "512_to_1023", "1024_to_max")
RX = {
    "upload": (64, [43, 8107, 308, 173, 984, 46507]),
    "rx-tcp-large": (128, [44, 4058, 318, 2347, 13, 92324]),
    "rx-tcp-small": (2, [31, 30019, 33083, 211, 13, 164]),
}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def pinned(path, digest):
    data = path.read_bytes()
    check(sha256(data).hexdigest() == digest, "digest mismatch: " + path.name)
    return data


def verify_extract(root):
    manifest = pinned(root / "manifest", RX_MANIFEST)
    hashes = {name: h for h, name in (s.split() for s in manifest.decode().splitlines())}
    for key, (mib, bins) in RX.items():
        name = key + ".receipt.json"
        r = json.loads(pinned(root / name, hashes[name]))
        check(r["integrity"] is True and r["status"] == "verified"
              and r["fit_allowed"] is False and r["performance_admissible"] is False, key)
        check(r["rx_bytes"] == mib * 2**20 and r["frames_total"] == sum(bins)
              and r["mac_bins"] == {f"frames_{b}_octets": n for b, n in zip(BINS, bins)}, key)


def layout():
    # Normal H3 fragment path only, MTU 1500 and NET_SKB_PAD == line size.
    request = (1500 + 36 + 7) & ~7
    frag = ((request + 32 + 31) & ~31) + 256
    return dict(request_B=request, fragment_B=frag, truesize_B=frag + 192,
                mapped_B=frag - 256 - 32, cleared_metadata_B=148 + 32)


def tx(frags, linearize=True, mss=1448):
    """Synthetic GSO. Header-only linear head, Ethernet/IPv4/TCP TS, no VLAN.

    Each pair describes (payload length, byte offset in page). Assumes successful
    maps and aligned payload after pulling. Counts no optional head reallocation.
    """
    for length, offset in frags:
        check(0 < length <= 4096 and 0 <= offset <= 4096-length, "bad page fragment")
    total = sum(n for n, _ in frags)
    check(0 < mss < total and len(frags) <= 17, "bad GSO fixture")
    pull = linearize and any(n <= 8 and off % 8 for n, off in frags)
    copied = total if pull else 0
    segments = (total + mss - 1) // mss
    sent = maps = bounce = pieces = 0
    for remaining, addr in ([(total, 0)] if pull else frags):
        while remaining:
            n = min(mss - sent % mss, remaining)
            if n <= 8 and addr % 8:
                bounce += n
            else:
                maps += 1
            pieces += 1
            remaining -= n
            addr += n
            sent += n
    check(sent == total and segments <= pieces <= segments + len(frags), "bad segmentation")
    return dict(linearized_B=copied, tiny_copy_B=bounce, header_copy_B=segments * 66,
                payload_maps=maps, descriptors=segments + pieces)


def audit():
    # All legal tiny-tail lengths and low address bits. No frequency inference.
    cases = tail_hits = 0
    for n in range(1, 10):
        for off in range(8):
            f = [(4096, 0), (n, off)]
            before, after = tx(f), tx(f, False)
            hit = n <= 8 and off != 0
            check(before["linearized_B"] == (4096+n if hit else 0), "precheck")
            check(after["tiny_copy_B"] == (n if hit else 0), "TSO data workaround")
            cases += 1
            tail_hits += hit
    # A long fragment can create a short piece only after the MSS split.
    split = tx([(1456, 1)])
    check(split["linearized_B"] == 0 and split["tiny_copy_B"] == 8, "MSS cut")
    f = [(4096, 0), (4, 1)]
    return dict(fit_allowed=False, rx_mtu1500_derived=layout(),
                physical_mac={k: dict(bins=b, total=sum(b), le127_pct=round(100*sum(b[:2])/sum(b), 2),
                                      ge1024_pct=round(100*b[-1]/sum(b), 2))
                              for k, (_, b) in RX.items()},
                synthetic_tx=dict(cases=cases, linearizations=tail_hits, mss_cut=split,
                                  current=tx(f), hypothetical_tso_only=tx(f, False)))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--receipts", type=Path)
    cli.add_argument("--kernel", type=Path)
    cli.add_argument("--driver", type=Path)
    args = cli.parse_args()
    if args.receipts:
        verify_extract(args.receipts)
    if args.kernel:
        for name, digest in KERNEL.items():
            pinned(args.kernel / name, digest)
    if args.driver:
        pinned(args.driver, DRIVER)
    print(json.dumps(audit(), indent=2))
