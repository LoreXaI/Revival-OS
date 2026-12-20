"""Common Q1 fixture. Mark each 64 KiB block with mode, seed and ordinal."""
from hashlib import sha256

BLOCK = 65536
HEADER = 32
TAGS = {"buffered": "QK01-MB-", "direct": "QK01-MD-"}


def parameters(scenario, mode):
    seed = scenario["seed"]
    size = scenario["storage"]["direct_mib"]
    if type(seed) is not int or not 0 <= seed <= 2_147_483_647:
        raise ValueError("fixture seed outside shell integer range")
    if type(size) is not int or not 1 <= size <= 8:
        raise ValueError("fixture size outside Q1 range")
    return f"{TAGS[mode]}{seed:010d}-", 16*size


def digest_for(scenario, mode):
    prefix, count = parameters(scenario, mode)
    digest = sha256()
    for i in range(count):
        head = f"{prefix}{i:012d}\n".encode("ascii")
        if len(head) != HEADER:
            raise ValueError("fixture marker width")
        digest.update(head)
        digest.update(bytes(BLOCK - HEADER))
    return digest.hexdigest()


def generate_command(scenario, mode):
    prefix, count = parameters(scenario, mode)
    # No payload crosses the monitor or serial port. A fresh file is built
    # inside the guest, independently of digest_for's Python byte stream.
    return (f"dd if=/dev/zero of=/run/qk.tail bs={BLOCK-HEADER} count=1 && "
            f"(set -e; i=0; while [ $i -lt {count} ]; do "
            f"printf '{prefix}%012d\\n' $i; cat /run/qk.tail; i=$((i+1)); done) "
            ">/run/qk.input")
