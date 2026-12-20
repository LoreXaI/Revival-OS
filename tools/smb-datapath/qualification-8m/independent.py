# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the synthetic producer over anonymous pipes. Log counts only."""
import json
import subprocess
import sys
import cryptography
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESCCM


def check(condition):
    if not condition:
        raise ValueError("interop mismatch")


def series():
    batches = [k * 1024 for k in (32, 64, 96, 120, 128)]
    boundaries = [b + d for b in batches for d in (-1, 0, 1)]
    responses = [k * 1024 + 80 for k in (120, 128, 256, 1024, 8192)]
    for key_id, batch in enumerate(batches, 1):
        for size in [0, 1, 15, 16, 17] + boundaries + responses:
            yield key_id, batch, size


def main():
    rejected = matches = 0
    cases = list(series())
    with subprocess.Popen(sys.argv[1:], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as p:
        p.stdin.write("".join(f"{n} {b}\n" for _, b, n in cases).encode())
        p.stdin.close()
        for i, (key_id, _, n) in enumerate(cases, 1):
            wire = p.stdout.read(n + 16)
            check(len(wire) == n + 16)
            aad = bytes([i]) + bytes(15) + n.to_bytes(4, "little") + bytes(2) + b"\x01" + bytes(9)
            nonce = aad[:11]
            block = bytes(range(i, 256)) + bytes(range(i))
            plain = block * (n // 256) + block[:n % 256]
            ref = AESCCM(bytes([key_id]) + bytes(15))
            check(ref.decrypt(nonce, wire, aad) == plain)
            matches += 1
            invalid = [(wire[:-1] + bytes([wire[-1] ^ 1]), aad), (wire, aad[:-1] + b"\x01")]
            if n:
                invalid.append((bytes([wire[0] ^ 1]) + wire[1:], aad))
            for data, auth in invalid:
                try:
                    ref.decrypt(nonce, data, auth)
                except InvalidTag:
                    rejected += 1
                else:
                    raise ValueError("invalid input accepted")
        check(not p.stdout.read(1) and p.wait() == 0)
    print(json.dumps(dict(cryptography=cryptography.__version__, cases=matches,
                          rejected=rejected, hardware=False)))


if __name__ == "__main__":
    main()
