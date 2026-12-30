# SPDX-License-Identifier: GPL-3.0-or-later
"""Read only. Reconstruct the expected TX-RA pair independently of the packaging code."""
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys
import zlib

TX = "377a61ca5cb926fc5e712fa9f07065fe8caa5df3d1050d1aefd8b98e2cd54271"
INPUT = "fe802db15776bf40fefceef58d24a8b8a7d40762e306219981c9b1675fbf07f0"
SEAL = "9ed16e98d3b0e1d4865f2867030d156820599d07a50ca4a66c279072e85418a6"
KERNEL = "revival-direct.uImage"
ROOT = "RootFS1-stock.bin"
FILES = {"diag.json"} | {d+"/"+f for d in ("forward","return")
                         for f in (KERNEL,ROOT,"SHA256SUMS")}
COMMON = ("config", "symvers", "modules_digest", "compared_modules", "module_notes",
          "cpio", "baseline", "p1", "return_p1", "p1_details", "dtb", "rootfs",
          "return_notes", "return_prefix", "rollback")
PREFIX = 7 * 262144


def check(ok, label):
    if not ok:
        raise ValueError(label)


def digest(data):
    return sha256(data).hexdigest()


def read_pair(directory, seal):
    paths = list(directory.rglob("*"))
    check(not any(p.is_symlink() for p in paths), "symlink")
    check({str(p.relative_to(directory)) for p in paths} == FILES | {"forward", "return"}, "files")
    result = {key:(directory/key).read_bytes() for key in sorted(FILES)}
    check(digest(result["diag.json"]) == seal, "receipt")
    manifest = json.loads(result["diag.json"])
    for side, field, image in (("forward", "forward", manifest["uImage"]),
                               ("return", "rollback", manifest["baseline"]["uImage"])):
        sums = f'{image}  {KERNEL}\n{manifest["rootfs"]}  {ROOT}\n'.encode()
        check(result[side+"/SHA256SUMS"] == sums and digest(sums) == manifest[field], "sums")
        check(digest(result[side+"/"+KERNEL]) == image, "kernel")
        check(digest(result[side+"/"+ROOT]) == manifest["rootfs"], "RootFS1")
    return result, manifest


def review(source, tx, final, replica):
    src, base = read_pair(source, INPUT)
    control, reference = read_pair(tx, TX)
    check(all(reference[k] == base[k] for k in COMMON), "ABI or return differs")
    driver = "obj/drivers/net/ethernet/marvell/mv643xx_eth.o"
    check(reference["artifacts"][driver] == base["artifacts"][driver], "Ethernet")
    check(all(src[k] == control[k] for k in FILES if k.startswith("return/")), "rollback")
    image = src["forward/"+KERNEL]
    body = image[64:]
    start,end = struct.unpack_from("<II", body, 40)
    size = end-start
    check(0 < size < len(body) and size % 8 == 0, "alignment")
    check(digest(body[:size]) == base["artifacts"]["obj/arch/arm/boot/zImage"], "zImage")
    check(digest(body[size:]) == base["dtb"], "SATA-01B")
    check(len(image)==base["image_B"]==PREFIX-base["prefix_free_B"], "prefix")
    label = b"Revival 1.91 DIAG v3-TX-RA"
    h = struct.pack(">7I4B32s", 0x27051956, 0, 0, len(body), 0x4000000,
                    0x4000000, zlib.crc32(body), 5, 2, 2, 0, label)
    header = h[:4] + struct.pack(">I", zlib.crc32(h)) + h[8:]
    named = header+body
    sums = f'{digest(named)}  {KERNEL}\n{base["rootfs"]}  {ROOT}\n'.encode()
    report = dict(base, uImage=digest(named), forward=digest(sums), profile="v3-tx-ra",
                  input_manifest_sha256=INPUT, forward_prefix=digest(named.ljust(PREFIX,b"\xff")))
    expected = dict(src)
    expected.update({"forward/"+KERNEL:named, "forward/SHA256SUMS":sums,
                     "diag.json":(json.dumps(report,indent=2,sort_keys=True)+"\n").encode()})
    check(not final.samefile(replica), "independent output")
    for folder in (final,replica):
        check(read_pair(folder,SEAL)[0] == expected, "replica")
    check(all(not (final/key).samefile(replica/key) for key in FILES), "shared file")
    return dict(input_manifest=INPUT, backup_TX=TX, receipt=SEAL,
                files={k:digest(v) for k,v in expected.items()}, label=label.decode(),
                header_crc32=header[4:8].hex(), data_crc32=header[24:28].hex(),
                payload=digest(body), zImage=digest(body[:size]), ethernet=base["artifacts"][driver],
                notes=base["artifacts"]["notes"], forward_prefix_ff=report["forward_prefix"],
                model_prefix_00=digest(named.ljust(PREFIX,b"\x00")),
                forward=report["forward"], image_B=len(named), prefix_free_B=PREFIX-len(named),
                independent_reconstruction=True, replica_equal=True,
                modules_rechecked_from_manifests=True, modules_reloaded=False,
                profile=report["profile"], signed_for_device=report["signed_for_device"],
                installed=report["installed"], physical_authorization=False,
                **{k:report[k] for k in COMMON if k not in ("cpio","baseline","p1_details")})


if __name__ == "__main__":
    print(json.dumps(review(*map(Path,sys.argv[1:])), indent=2, sort_keys=True))
