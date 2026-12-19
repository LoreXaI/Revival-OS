"""Compile mv643xx refill, teardown and poll functions with a host device stub."""
from pathlib import Path
import subprocess
import sys
import tempfile


def extract(source, signature):
    start = source.rindex("static " + signature + "(")
    return source[start:source.index("\n}", start) + 2] + "\n"


def verify(path):
    source = path.read_text()
    shared = source[source.index("#define MV643XX_POLL_QUANTUM"):
                    source.index("static int mv643xx_eth_next_queue")]
    signatures = ["int rxq_refill", "void rxq_deinit", "int mv643xx_eth_next_queue"]
    if "static int mv643xx_eth_refill(" in source:
        signatures.extend(["int mv643xx_eth_refill", "int mv643xx_eth_rx_poll",
                           "bool mv643xx_eth_repoll", "void mv643xx_eth_complete"])
    signatures.extend(["int mv643xx_eth_poll", "inline void oom_timer_wrapper",
                       "int mv643xx_eth_open", "int mv643xx_eth_stop"])
    body = shared + "".join(extract(source, sig) for sig in signatures)
    flags = ["-DSAMPLE"] if "poll_start(" in source else []
    if "u8 refill_deferred;" in source:
        flags.append("-DRECOVER=1")
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        (root / "refill.inc").write_text(body)
        (root / "check.c").write_bytes(Path(__file__).with_name("check.c").read_bytes())
        subprocess.run(["cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror",
                        "-O1", "-g", "-fsanitize=address,undefined", "-fno-sanitize-recover=all", "-no-pie",
                        *flags, "check.c", "-o", "check"], cwd=root, check=True)
        print(path, flush=True)
        subprocess.run(["./check"], cwd=root, check=True, timeout=15)


if __name__ == "__main__":
    for name in sys.argv[1:] or ["mv643xx_eth.c", "02.c"]:
        verify(Path(name))
