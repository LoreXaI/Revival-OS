#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Read private release pairs only. Replay synthetic NOR boundaries, not a physical writer."""
from argparse import ArgumentParser
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys
import zlib

import package as pkg

TRANSITIONS = "c3ade1a09bf4d7a1b2cf98d91062a92d18df8f7415a3208f376f0f7e6837caaa"


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(data):
    return sha256(data).hexdigest()


def image(raw, dtb, label, zpin, budget):
    check(len(raw) > 64 and len(raw) <= budget, "length")
    data = raw[64:]
    hdr = struct.pack(">7I4B32s", 0x27051956, 0, 0, len(data), 0x4000000, 0x4000000,
                      zlib.crc32(data), 5, 2, 2, 0, label)
    check(raw[:64] == hdr[:4] + struct.pack(">I", zlib.crc32(hdr)) + hdr[8:], "U-Boot")
    start, end = struct.unpack_from("<II", data, 40)
    size = end - start
    check(0 < size < len(data) and not size % 8 and sha(data[:size]) == zpin and data[size:] == dtb,
          "zImage + DTB")


def verify(a):
    hr = pkg.tools(a.repo)
    read = hr["read"]
    folder = a.sim / "tools/kirkwood-sim"
    read(folder / "diagv3/rebase/transitions.py", TRANSITIONS)
    read(folder / "diagv3/rebase/align.py", "2928cf7e8405e16d31ac2912dc0ef78c29c55ae5759b8dbc307ded4227b89695")
    sys.path.insert(0, str(folder))
    from diagv3.rebase import transitions as tr
    check(Path(tr.__file__).resolve() == (folder / "diagv3/rebase/transitions.py").resolve(), "simulator")
    kit, pair = hr["KIT"], hr["PAIR"]
    check(kit["KERNEL_PREFIX"] == tr.PREFIX and kit["ERASEBLOCK"] == tr.ERASE, "layout")
    data = read(a.first / "diag.json")
    d = json.loads(data)
    label = pkg.SMALL_LABEL if a.compact else pkg.LABEL
    if a.compact:
        check(d["profile"] == pkg.SMALL_PROFILE and d["compact_mode"] == 8
              and d["modes"] == [0,1,3,4,8] and d["artifacts"][pkg.READ] == pkg.SMALL_OBJECT
              and d["artifacts"]["notes"] == "5a688da9f33e72f2db282f38a2706d0ab676f5f4e0accd421f93f23c0c03e1d4",
              "COMPACT")
    else:
        check(d["profile"] == pkg.PROFILE and d["native512_mode"] == 5 and d["bounded_mode"] == 6
              and d["artifacts"]["notes"] == "07eb67fc67e0ccbaeec20543944c01c308aeecea7ab50d2977447b7ed209bd00",
              "03B")
    check(d["label"] == label.decode()
          and d["endpoint"] == "/proc/revival_ra" and d["p1"] == d["return_p1"] == pkg.P1
          and d["p1_manifest"] == pkg.META and d["rollback"] == tr.H3 and d["rootfs"] == tr.RAM
          and d["dtb"] == hr["DTB"] and d["symvers"] == hr["SYMVERS"]
          and d["config"] == hr["CONFIG"] and d["modules_digest"] == hr["MODULES"]
          and d["return_notes"] == hr["BASE"]["notes"] != d["artifacts"]["notes"]
          and d["artifacts"][pkg.MAC] == hr["BASE"][pkg.MAC]
          and d["p1_modules_dep"] == pkg.DEP and d["disarmed"] is True
          and all(d[key] is False for key in ("usb_write", "installed", "signed_for_device", "device_authorized")),
          "metadata")
    stock = a.lab / "eth-06/a/napi96"
    dtb = read(stock / "dtb-a/H3-01B.dtb", d["dtb"])
    paths = [Path("diag.json")]
    prefixes = {}
    controls = 0
    for side, seal in (("forward", "forward"), ("return", "rollback")):
        path = a.first / side
        keys = (pair["KERNEL"], pair["INIT"], "SHA256SUMS")
        paths += [Path(side) / k for k in keys]
        read(path / "SHA256SUMS", d[seal])
        raw, ram = kit["rescue_pair"](path, 9 << 20)
        check(sha(raw) == d[side + "_prefix"] and sha(ram) == tr.RAM, "pair readback")
        diag = side == "forward"
        if not diag:
            for k in keys:
                check(read(path / k) == read(stock / "kit/pair-forward" / k), "different H3 stock " + k)
        u = read(path / pair["KERNEL"], (d if diag else d["baseline"])["uImage"])
        check(len(u) == (d if diag else d["baseline"])["image_B"] and
              len(u) == tr.PREFIX - (d if diag else d["baseline"])["prefix_free_B"], "margin")
        label = (pkg.SMALL_LABEL if a.compact else pkg.LABEL) if diag else b"Revival 1.91 H3 NAPI 01B"
        expected = (d["artifacts"] if diag else hr["BASE"])["obj/arch/arm/boot/zImage"]
        image(u, dtb, label, expected, tr.PREFIX)
        for offset in (4, 32, 75, -1):
            broken = bytearray(u)
            broken[offset] ^= 1
            try:
                image(bytes(broken), dtb, label, expected, tr.PREFIX)
            except ValueError:
                controls += 1
            else:
                raise ValueError("unrejected mutation")
        zero = u.ljust(tr.PREFIX, b"\0")
        check(sha(zero) == d["prefix_00"][side] and raw != zero, "QTS padding")
        prefixes[side] = {"00": zero, "ff": raw}
    for path in paths:
        x, y = a.first / path, a.replica / path
        check(not x.samefile(y) and read(x) == read(y), "replica " + str(path))
    # No p1 transition. A single pinned digest represents its unmodified bytes.
    p1 = (bytes.fromhex(pkg.P1),)
    root = tuple(tr.blocks(ram, tr.ERASE))
    simulations = {}
    for fill in ("00", "ff"):
        states = {name: tr.State(tuple(tr.blocks(prefixes[k][fill], tr.ERASE)), root, p1)
                  for name, k in (("H3", "return"), ("READ03B", "forward"))}
        other = "ff" if fill == "00" else "00"
        for name, side in (("H3", "return"), ("READ03B", "forward")):
            end = states[name]
            wrong = replace(end, kernel=tuple(tr.blocks(prefixes[side][other], tr.ERASE)))
            check(not tr.admitted(wrong, end, complete=True, readback=wrong), "opposite fill")
            controls += 1
        controls += tr.reject_mixtures(states)
        for name, src, dst in (("forward", "H3", "READ03B"), ("return", "READ03B", "H3")):
            result = tr.route(states[src], states[dst], states["H3"], vendor=True, usb_first=False)
            check(not any(k.startswith("p1") for k in result["boundaries"]), "USB changed")
            simulations[fill + "_" + name] = result
    return dict(manifest=sha(data), forward=d["forward"], rollback=d["rollback"], p1=pkg.P1,
                simulator=TRANSITIONS, negative_controls=controls, independent_files=len(paths),
                simulations=simulations, scope="symbolic vendor, protected sentinels, no physical operations")


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--compact", action="store_true")
    for key in ("repo", "lab", "sim", "first", "replica"):
        cli.add_argument(key, type=Path)
    print(json.dumps(verify(cli.parse_args()), indent=2, sort_keys=True))
