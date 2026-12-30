import unittest

from member_pair import check
from meta.check import member, checksum, put, SMALL


def pair():
    return [(SMALL, bytes(4096) + member(i), bytes(4096) + member(i, ready=True)) for i in range(2)]


class Members(unittest.TestCase):
    def test_clean_remount(self):
        rows = pair()
        for i, (n, src, dst) in enumerate(rows):
            sb = bytearray(dst[4096:])
            put(sb, 192, "Q", 10)
            put(sb, 200, "Q", 23)
            checksum(sb)
            rows[i] = n, src, dst[:4096] + sb
        check(rows)

    def test_single_member_failures(self):
        for i in range(2):
            for pos in (8, 16, 80, 144, 168, 186, 188, 200, 216, 256):
                with self.subTest(role=i, byte=pos), self.assertRaises(ValueError):
                    rows = pair()
                    n, src, dst = rows[i]
                    sb = bytearray(dst[4096:])
                    sb[pos] ^= 1
                    if pos != 216:
                        checksum(sb)
                    rows[i] = n, src, dst[:4096] + sb
                    check(rows)

    def test_mixed_and_nonempty(self):
        rows = pair()
        n, src, dst = rows[0]
        for bad in [src, b"X" + dst[1:], dst[:-1]]:
            with self.assertRaises(ValueError):
                check([(n, src, bad), rows[1]])


if __name__ == "__main__":
    unittest.main()
