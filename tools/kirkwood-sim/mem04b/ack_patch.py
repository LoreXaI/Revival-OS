# SPDX-License-Identifier: GPL-3.0-or-later
"""Extend only a fresh private copy of the pre-instrumented QK-01 ARM926 guest."""

import sys
from pathlib import Path

from mem04.kernel import KERNEL as BASE
from mem04.kernel_source import check, digest

FILES = {
    "net/ipv4/tcp.c": "0f7488ee3b528fdcaf09b5b61b937dbb2f13a369c780d59f4cc5e56063de33aa",
    "net/ipv4/tcp_input.c": "e916c1fe7dd1f1938ba582b80edce434ff50e4c6f07c969a80738b810fa29e80",
    "net/core/sock.c": "60b4d3c365c4e9e10597061b2b66e5b14ec667bcd20f8069c1719caef7c24300",
}
PROTO = "void ab_mark(const struct sock *sk, char tag, u32 detail, u32 detail2);\n"


def edit(text, old, new):
    check(text.count(old) == 1, old)
    return text.replace(old, new)


def tcp(text):
    p = "static void m4_begin(struct sock *sk)"
    text = edit(
        text, p, Path(__file__).with_name("ack_probe.inc").read_text() + "\n" + p
    )
    text = edit(text, "port > 10029", "port > 10030")
    text = edit(
        text,
        "m4_base = tcp_sk(sk)->write_seq;",
        """m4_base = tcp_sk(sk)->write_seq;
		ab_mode = (port - 10001) % 6;
		ab_count = 0;
		ab_t0 = ktime_get_ns();
		ab_paused = false;
		ab_sk = sk;
		ab_mark(sk, 'S', 0, 0);""",
    )
    text = edit(text, 'seq_printf(m, "M4H', 'ab_show(m);\n\tseq_printf(m, "M4H')
    text = edit(
        text,
        "restart:\n\tmss_now = tcp_send_mss(sk, &size_goal, flags);",
        """restart:
	mss_now = tcp_send_mss(sk, &size_goal, flags);
	ab_mark(sk, 'T', size_goal, mss_now);""",
    )
    text = edit(
        text,
        "new_segment:\n\t\t\tif (!sk_stream_memory_free(sk))",
        """new_segment:
			if (ab_intervene(sk))
				goto restart;
			ab_mark(sk, 'G', process_backlog, size_goal);
			if (!sk_stream_memory_free(sk))""",
    )
    text = edit(
        text,
        "process_backlog = 0;\n\t\t\t\tif (sk_flush_backlog(sk))\n\t\t\t\t\tgoto restart;",
        """process_backlog = 0;
				ab_mark(sk, 'F', 0, 0);
				if (sk_flush_backlog(sk)) {
					ab_mark(sk, 'D', 1, 0);
					goto restart;
				}
				ab_mark(sk, 'D', 0, 0);""",
    )
    text = edit(
        text,
        "m4_row = m4_save(sk,",
        "ab_mark(sk, 'W', m4_site, copied);\n\t\tm4_row = m4_save(sk,",
    )
    text = edit(
        text,
        "ret = tcp_sendmsg_locked(sk, msg, size);\n\trelease_sock(sk);",
        """ret = tcp_sendmsg_locked(sk, msg, size);
	ab_mark(sk, 'L', ret, 0);
	release_sock(sk);
	ab_mark(sk, 'U', ret, 0);""",
    )
    return text


def ack(text):
    p = "static void tcp_sndbuf_expand(struct sock *sk)"
    text = edit(text, p, PROTO + "\n" + p)
    p = "sack_state.first_sackt = 0;"
    text = edit(text, p, "ab_mark(sk, 'A', ack, 0);\n\t" + p)
    p = "tcp_rack_update_reo_wnd(sk, &rs);"
    text = edit(text, p, "ab_mark(sk, 'R', 0, 0);\n\t" + p)
    p = "if (tcp_should_expand_sndbuf(sk)) {"
    text = edit(
        text, p, "ab_mark(sk, 'B', 0, 0);\n\t" + p + "\n\t\tab_mark(sk, 'Y', 0, 0);"
    )
    p = "tp->snd_cwnd_stamp = tcp_jiffies32;\n\t}\n\n\tINDIRECT_CALL_1"
    return edit(
        text,
        p,
        "tp->snd_cwnd_stamp = tcp_jiffies32;\n\t}\n\tab_mark(sk, 'E', 0, 0);\n\n\tINDIRECT_CALL_1",
    )


def core(text):
    p = "void sk_get_meminfo(const struct sock *sk, u32 *mem)"
    text = edit(text, p, PROTO + "\n" + p)
    p = "mem[SK_MEMINFO_DROPS] = atomic_read(&sk->sk_drops);"
    return edit(
        text,
        p + "\n}",
        p
        + "\n\tab_mark(sk, 'O', mem[SK_MEMINFO_SNDBUF], mem[SK_MEMINFO_WMEM_QUEUED]);\n}",
    )


def apply(directory):
    check(directory.resolve().parent == Path("/dev/shm"), "private tmpfs")
    check(digest(directory / "build/arch/arm/boot/zImage") == BASE, "MEM04")
    outputs = {}
    for (name, pin), fn in zip(FILES.items(), (tcp, ack, core), strict=True):
        p = directory / "linux" / name
        check(
            p.resolve().is_relative_to(directory.resolve())
            and p.stat().st_nlink == 1
            and digest(p) == pin,
            name,
        )
        outputs[p] = fn(p.read_text())
    for p, s in outputs.items():
        p.write_text(s)


if __name__ == "__main__":
    apply(Path(sys.argv[1]))
