# SPDX-License-Identifier: GPL-3.0-or-later
"""Instrument the pinned disposable source after byte-identical zImage replay."""

import re
import sys
from pathlib import Path

from .kernel_source import check, digest

ORIGINAL = "2c0e1ba396acbaff5b01d05bbde7bfcb185c194026034667d1f4860631116819"


def apply(directory):
    check(digest(directory / "build/arch/arm/boot/zImage") == ORIGINAL, "base")
    p = directory / "linux/net/ipv4/tcp.c"
    check(
        digest(p) == "c6b7a289575b036e85bee9649eace02f2018f155e543de15df89f88dac47e5dd",
        "tcp",
    )
    raw = p.read_text()
    start = raw.index("int tcp_sendmsg_locked(")
    end = raw.index("EXPORT_SYMBOL_GPL(tcp_sendmsg_locked);")
    body = raw[start:end]
    sites = iter(range(1, 9))
    check(body.count("goto wait_for_space;") == 8, "sites")
    body = re.sub(
        "goto wait_for_space;",
        lambda _: "{ m4_site = " + str(next(sites)) + "; goto wait_for_space; }",
        body,
    )
    changes = [
        (
            "long timeo;",
            "long timeo;\n\tstruct m4_return *m4_row = NULL;\n\tint m4_site = 0;\n\n\tm4_begin(sk);",
        ),
        (
            "wait_for_space:",
            "wait_for_space:\n\t\tm4_row = m4_save(sk, m4_site, size_goal, mss_now, size, copied, timeo);",
        ),
        (
            "err = sk_stream_wait_memory(sk, &timeo);",
            "err = sk_stream_wait_memory(sk, &timeo);\n\t\tif (m4_row) m4_row->wait = err;",
        ),
        (
            "return copied + copied_syn;",
            "return m4_end(sk, m4_row, copied + copied_syn);",
        ),
        ("return err;", "return m4_end(sk, m4_row, err);"),
    ]
    for a, b in changes:
        check(body.count(a) == 1, a)
        body = body.replace(a, b)
    p.write_text(
        raw[:start]
        + Path(__file__).with_name("kernel_probe.inc").read_text()
        + "\n"
        + body
        + raw[end:]
    )


if __name__ == "__main__":
    apply(Path(sys.argv[1]))
