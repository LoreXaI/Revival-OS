"""Reproduce the N256 500 ms control from the exact 300 ms ARM image."""
import hashlib
from pathlib import Path
import sys


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def pulse(src, dest):
    require(src.is_file(), f"Input mancante: {src}")
    data = src.read_bytes()
    require(hashlib.sha256(data).hexdigest() ==
            "aa0507823a49b44a53d7735a56c758c866d7a4af8f1f8f46fbef28d64bb9ecb8",
            "Atteso il monitor N256 originale")
    require(data[0xd99b6:0xd99cc] == b"lcd_refresh\0lcd_drawn\0" and
            data[0x4bd4:0x4bdc] == bytes.fromhex("4b7f94e20080aae2") and
            data[0x4bf4:0x4bf8] == bytes.fromhex("042047e0"), "Istruzioni ARM inattese")
    # ADDS r7, r4, #300 -> #500. Only the rotated immediate changes.
    out = data[:0x4bd4] + bytes([500 // 4]) + data[0x4bd5:]
    require(hashlib.sha256(out).hexdigest() ==
            "b94a71b371d54c0677010cfe4b5493d6f30f98257497743cb86b9e5032a51559",
            "Controllo a 500 ms inatteso")
    with dest.open("xb") as target:
        target.write(out)
    dest.chmod(0o500)


if __name__ == "__main__":
    require(len(sys.argv) == 3, "Uso: period.py QCONTROL_REF NUOVO_FILE")
    pulse(Path(sys.argv[1]), Path(sys.argv[2]))
