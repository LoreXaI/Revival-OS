"""Run an already-built fixture binary on temporary host files only."""
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
import tempfile


def expected(name, mib):
    data = sha256()
    for i in range(8 * mib):
        data.update(i.to_bytes(2, "little") + name.encode() * (131072 - 2))
    return data.hexdigest()


def check(ok):
    if not ok:
        raise ValueError("fixture check failed")


def test(work, cmd):
    def launch(*args):
        return subprocess.Popen([*cmd, *args], cwd=work, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True)

    def verify(proc, success=True):
        out, err = proc.communicate(timeout=30)
        if not success:
            check(proc.returncode in (1, 2))
            return
        if proc.returncode:
            raise RuntimeError(err)
        row = dict(x.split("=") for x in out.split()[2:])
        check(row["blocks"] == "128")
        check(0 <= int(row["p50_ns"]) <= int(row["p95_ns"]) <=
              int(row["p99_ns"]) <= int(row["elapsed_ns"]))

    a, b = [work / f"sata-{name}.bin" for name in "ab"]
    b.symlink_to(a)
    for mode in ("read", "create"):
        verify(launch(mode, "b", "16"), False)
    check(not a.exists())
    b.unlink()
    for args in (("read", "a", "16"), ("create", "c", "16"), ("create", "a", "1025")):
        verify(launch(*args), False)
    for name in "ab":
        verify(launch("create", name, "16"))
        verify(launch("create", name, "16"), False)
        verify(launch("read", name, "1"), False)
        verify(launch("read", name, "16"))
    for proc in [launch("read", name, "16") for name in "ab"]:
        verify(proc)
    for name, path in zip("ab", (a, b)):
        result = sha256(path.read_bytes()).hexdigest()
        check(result == expected(name, 16))
        print(name, result)
    with a.open("r+b") as f:
        f.write(b"!")
    check(sha256(a.read_bytes()).hexdigest() != expected("a", 16))
    print("PASS create, read, two readers, SHA-256, corruption and refusal cases")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("test_io.py [emulator ...] /absolute/path/to/io")
    with tempfile.TemporaryDirectory() as d:
        test(Path(d), sys.argv[1:])
