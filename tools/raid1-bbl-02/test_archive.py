"""Private-free export regressions, with the same chunking as the dashboard."""
import base64
import io
import json
import tarfile
import unittest

from archive import sha, verify
from meta.check import member, checksum, put, SMALL, UUID


def sample(mutate=None):
    raw = [member(i) for i in range(2)]
    if mutate:
        mutate(raw)
    records = {}
    key = b""
    rows = []
    for i, sb in enumerate(raw):
        name = f"role{i}.bin"
        records[name] = bytes(4096) + sb
        rows.append(f"{name} {SMALL} {SMALL-16} {sha(records[name])}")
        key += SMALL.to_bytes(8, "little") + sb[4:100] + sb[128:164] + sb[168:184] + bytes([i])
    token = sha(key)
    fs, boot = [f"00000000-0000-0000-0000-00000000000{i}" for i in (1, 2)]
    records["manifest"] = ("\n".join([f"BBL1 {token} {UUID}", *rows]) + "\n").encode()
    records["services"] = f"{UUID} {fs} {boot} sdb 1 sdc 2\nsmb-ro\n".encode()
    intent = dict(id="1"*32, mode="enable-bbl", array_uuid=UUID, filesystem_uuid=fs, boot=boot,
                  token=token, services_sha256=sha(records["services"]), mdadm="4.3", a="a"*64, b="b"*64)
    records["intent"] = json.dumps(intent).encode()
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w") as tar:
        for name in ("intent", "services", "manifest", "role0.bin", "role1.bin"):
            item = tarfile.TarInfo(name)
            item.mode = 0o600
            item.size = len(records[name])
            tar.addfile(item, io.BytesIO(records[name]))
        size = tar.offset + 1024
    data = stream.getvalue()[:size]
    parts = [base64.b64encode(data[i:i+4096]).decode() for i in range(0, size, 4096)]
    return dict(schema=1, id=intent["id"], base64=parts)


class Archive(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(verify(sample())["files"], 5)

    def test_bad_checksum_with_consistent_manifest(self):
        with self.assertRaises(ValueError):
            verify(sample(lambda s: put(s[1], 216, "I", 0)))

    def test_valid_checksums_inconsistent_pair(self):
        for index, fmt, value in [(160, "I", 0), (200, "Q", 20), (8, "I", 1),
                                  (80, "Q", SMALL-16), (208, "Q", 0)]:
            def change(s):
                put(s[1], index, fmt, value)
                checksum(s[1])
            with self.subTest(index=index), self.assertRaises(ValueError):
                verify(sample(change))

    def test_incomplete(self):
        data = sample()
        data["base64"].pop()
        with self.assertRaises(ValueError):
            verify(data)


if __name__ == "__main__":
    unittest.main()
