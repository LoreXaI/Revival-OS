"""RAM-only image compatibility and interruption model. No installer or device I/O."""
import argparse
from dataclasses import dataclass, replace
import json
from pathlib import Path
import runpy

from .align import P1, TX, check, read, sha

MANIFESTS = {
    "TX": "8252a9b26e36c5a67d547f8bbbf2d1e4576d928d899084137ae20232556b6431",
    "RX": "0b33a75c963e9f0d0a5f426ee0b5aa8a09bfcf69bc55ac720d7ae2a55d13dbb4",
}
H3 = "ec53dde349cdddf75a1e0826d65916186d1b6cc6eeeba1ae9cee4a63dda08f87"
RAM = "217a04359f43607524f885fec439ab102dbcc9854ce5780844b66fe95ff0a86b"
READBACK = "5f7c9ec36f4d8d6450d95b33085a23279cad748ed4d296e3f759562246060cbf"
ERASE = 256 << 10
PREFIX = 7 * ERASE
PAGE = 4096
PROTECTED = ("mtd0", "mtd1_tail", "mtd3", "mtd4", "mtd5", "GPT", "p2")


def blocks(data, unit, common=()):
    check(data and len(data) % unit == 0, "block size")
    # Keep one copy of each unchanged page across images.
    for i in range(len(data) // unit):
        chunk = data[i*unit:(i+1)*unit]
        yield common[i] if i < len(common) and chunk == common[i] else chunk


@dataclass(frozen=True)
class State:
    kernel: tuple  # mtd1 prefix
    root: tuple    # mtd2
    p1: tuple
    protected: tuple = PROTECTED  # symbolic sentinels for unmodified regions


def admitted(actual, expected, *, complete, readback):
    # A model of the release decision, never a claim about bootloader behaviour.
    return complete and readback == actual == expected and actual.protected == PROTECTED


def rescue(interrupted, baseline):
    check(interrupted.protected == baseline.protected == PROTECTED, "outside recovery scope")
    # Only the three replaceable regions are available to the abstract rescue.
    return replace(interrupted, kernel=baseline.kernel, root=baseline.root, p1=baseline.p1)


def changed(a, b):
    check(len(a) == len(b), "size")
    return [i for i in range(len(a)) if a[i] != b[i]]


def sequence(state, field, target, flash):
    """Model the changing blocks only. Full writes of unchanged data are unobservable."""
    first = getattr(state, field)
    for i in changed(first, target):
        old = getattr(state, field)
        new = target[i]
        check(len(new) == len(old[i]), "unit")
        def update(chunk):
            return replace(state, **{field: old[:i] + (chunk,) + old[i+1:]})
        if flash:
            yield "erased", update(b"\xff" * len(new))
        split = len(new) // 2
        tail = b"\xff" * (len(new) - split) if flash else old[i][split:]
        yield "partial", update(new[:split] + tail)
        state = update(new)
        yield "block", state


def route(start, end, baseline, *, vendor, usb_first):
    check(start.root == end.root == baseline.root and start.kernel != end.kernel, "route")
    steps = [("kernel", end.kernel, True)]
    if vendor:
        # Non-bootable placeholders: no claim about vendor image bytes or write order.
        steps = [("kernel", (b"\x57"*ERASE,)*7, True),
                 ("root", (b"\xa5"*ERASE,)*36, True), *steps, ("root", end.root, True)]
    usb = ("p1", end.p1, False)
    steps.insert(0 if usb_first else len(steps), usb)
    state = start
    counts = {}
    exact = 0
    for field, chunks, flash in steps:
        for phase, state in sequence(state, field, chunks, flash):
            counts[field+"_"+phase] = counts.get(field+"_"+phase, 0) + 1
            if state == end:
                exact += 1
            else:
                check(not admitted(state, end, complete=True, readback=state), "false commit")
            check(not admitted(state, end, complete=False, readback=state), "unfinished")
            check(not admitted(state, baseline, complete=False, readback=state), "unsafe fallback")
            restored = rescue(state, baseline)
            check(admitted(restored, baseline, complete=True, readback=restored), "recovery")
    check(admitted(state, end, complete=True, readback=end), "endpoint")
    check(not admitted(state, end, complete=True, readback=start), "different readbacks")
    check(("root_block" in counts) == vendor, "mtd2 history")
    return dict(boundaries=counts, exact_before_commit=exact,
                interrupted_recovery_cases=sum(counts.values()))


def reject_mixtures(profiles):
    rejected = 0
    for name, end in profiles.items():
        def refuse(state):
            check(not admitted(state, end, complete=True, readback=state), "unbound "+name)
        for other in profiles.values():
            if other != end:
                refuse(other)
                refuse(replace(end, kernel=other.kernel))
                rejected += 2
                if end.p1 != other.p1:
                    refuse(replace(end, p1=other.p1))
                    rejected += 1
        for field in ("root", "kernel", "p1"):
            parts = getattr(end, field)
            bad = bytes([parts[-1][0] ^ 1]) + parts[-1][1:]
            refuse(replace(end, **{field: parts[:-1]+(bad,)}))
            rejected += 1
        for i in range(len(PROTECTED)):
            corrupted = replace(end, protected=PROTECTED[:i] + ("altered",) + PROTECTED[i+1:])
            refuse(corrupted)
            try:
                rescue(corrupted, profiles["H3"])
            except ValueError:
                rejected += 1
            else:
                raise ValueError("accepted out-of-scope change")
    return rejected


def load(lab, extra=None):
    tool = Path(__file__).resolve().parents[4]/"kit/preflight-nor.py"
    read(tool, READBACK)
    preflight = runpy.run_path(str(tool))
    check(preflight["KERNEL_PREFIX"] == PREFIX and preflight["ERASEBLOCK"] == ERASE, "layout")
    folder = lab/"diag-v3-final/c"
    paths = {"TX": folder/"tx", "RX": folder/"rx/pack/kit"}
    pins = MANIFESTS.copy()
    if extra:
        paths["ONE"], pins["ONE"] = extra
        check(pins["ONE"] not in MANIFESTS.values(), "distinct derived kit")

    def pair(path, fingerprint):
        read(path/"SHA256SUMS", fingerprint)
        padded, ram = preflight["rescue_pair"](path, 9 << 20)
        image = (path/"revival-direct.uImage").read_bytes()
        check(image.ljust(PREFIX, b"\xff") == padded and sha(ram) == RAM, "stock pair")
        return image, ram

    original = pair(lab/"eth-06/a/napi96/kit/pair-forward", H3)
    current = read(lab/"raid1-bbl-02/a/v2/candidate.ext4", P1)
    check(len(current) == 128 << 20, "p1 length")
    usb = tuple(blocks(current, PAGE))
    images = {"H3": (original[0], usb)}
    receipts = {"H3": dict(pair=H3, p1=P1, uImage=sha(original[0]))}
    for name, path in paths.items():
        info = json.loads(read(path/"diag.json", pins[name]))
        check(info["rollback"] == H3 and info["return_p1"] == P1 and
              info["rootfs"] == RAM and info["installed"] is False and
              info["signed_for_device"] is False, "profile")
        check(pair(path/"return", H3) == original, "independent H3")
        body, ram = pair(path/"forward", info["forward"])
        check(ram == original[1] and sha(body) == info["uImage"] and
              sha(body.ljust(PREFIX,b"\xff")) == info["forward_prefix"] and
              sha(original[0].ljust(PREFIX,b"\xff")) == info["return_prefix"], "prefix")
        if name == "TX":
            check(info["rebase"]["original"] == TX and info["p1"] == P1 and
                  info["rebase"]["device_authorized"] is False, "TX rebase")
            pages = usb
        else:
            check(info["rootfs_change"] is False and info["return_rootfs"] == RAM and
                  info["physical_authorization"] is False and
                  sha(body.ljust(PREFIX,b"\0")) == info["forward_prefix_00"], "reduced")
            sums = read(path/"p1/SHA256SUMS", info["p1_manifest"])
            check(sums == f'{info["p1"]}  forward.ext4\n{P1}  return.ext4\n'.encode() and
                  read(path/"p1/return.ext4", P1) == current, "USB rollback")
            pages = tuple(blocks(read(path/"p1/forward.ext4", info["p1"]), PAGE, usb))
            check(len(changed(usb,pages)) == info["p1_build"]["changed_blocks"] > 0, "USB delta")
        images[name] = body, pages
        receipts[name] = dict(manifest=pins[name], pair=info["forward"],
                              p1=info["p1"], uImage=info["uImage"])
    return images, tuple(blocks(original[1], ERASE)), receipts


def replay(lab, extra=None):
    images, root, receipts = load(lab, extra)
    routes = [("H3","TX"), ("TX","H3"), ("TX","RX"), ("H3","RX"), ("RX","H3")]
    if extra:
        routes.extend([("H3","ONE"), ("ONE","H3")])
    profiles = {}
    for value in (255,0):
        for name,(body,pages) in images.items():
            tag = f"{value:02x}"
            padded = body.ljust(PREFIX, bytes([value]))
            profiles[name+"-"+tag] = State(tuple(blocks(padded,ERASE)),root,pages)
            receipts[name]["prefix_"+tag] = sha(padded)
    negatives = 0
    for tag in ("ff","00"):
        subset = {k[:-3]: v for k,v in profiles.items() if k.endswith(tag)}
        negatives += reject_mixtures(subset)
        for k,v in subset.items():
            wrong = profiles[k+("-ff" if tag == "00" else "-00")]
            check(not admitted(wrong, v, complete=True, readback=wrong), "padding")
            negatives += 1
    runs = []
    for src, dst in routes:
        for tag in ("ff","00"):
            start, end = profiles[src+"-"+tag], profiles[dst+"-"+tag]
            baseline = profiles["H3-"+tag]
            for vendor in (False, True):
                for usb_first in ((False, True) if start.p1 != end.p1 else (False,)):
                    result = route(start,end,baseline,vendor=vendor,usb_first=usb_first)
                    runs.append(dict(source=src,destination=dst,pad=tag,
                                     vendor_placeholder=vendor,usb_first=usb_first,**result))
    return dict(profiles=receipts,rootfs=RAM,runs=runs,negative_cases=negatives,
                interrupted_recovery_cases=sum(r["interrupted_recovery_cases"] for r in runs),
                unchanged_through_vendor=False, physical_authorization=False, writer_tested=False)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("lab", type=Path)
    cli.add_argument("--combined", type=Path)
    cli.add_argument("--manifest")
    args = cli.parse_args()
    check(bool(args.combined) == bool(args.manifest), "combined kit and reviewed pin required")
    print(json.dumps(replay(args.lab, (args.combined,args.manifest) if args.combined else None),
                     indent=2,sort_keys=True))
