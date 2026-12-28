# SPDX-License-Identifier: GPL-3.0-or-later
"""Delay the ACK path only until a fixed time after first data."""

from unittest.mock import patch

from . import admission, boundary, budget, lowat, transfer
from .transfer import HERE, check


def plan():
    rows = admission.plan()
    selected = [d for d in rows if d["size"] > 131072]
    return [dict(rows[0], stall=False)] + [
        dict(d, stall=k)
        for i, d in enumerate(selected)
        for k in ((False, True) if i < 5 else (True, False))
    ]


def instrument():
    src = admission.instrument()
    for a, b in (
        (
            "    unsigned partial=0,",
            "    unsigned advanced=0,charged=0;\n    unsigned partial=0,",
        ),
        (
            "if(!calls) firstbytes=n;",
            """if(!calls) {
            firstbytes=n;
            struct tcp_info s;
            socklen_t sl=sizeof s;
            CHECK(!getsockopt(fd,IPPROTO_TCP,TCP_INFO,&s,&sl));
            advanced=s.tcpi_bytes_acked-info.tcpi_bytes_acked;
            charged=x.queued;
        }""",
        ),
        ('    puts("");', '    printf(" %u %u",advanced,charged); puts("");'),
    ):
        check(src.count(a) == 1, "anchor")
        src = src.replace(a, b)
    return src


def acquire(lab, work):
    from sim07c.guest import run

    class Gate(run.Conditioner):
        edge = None

        def when(self, ns, side, frame):
            target = super().when(ns, side, frame)
            if self.case["stall"]:
                if not side and self.due[0] > ns and self.edge is None:
                    self.edge = ns + 25000000
                if side and self.edge and self.acks and target is not None:
                    target = self.due[1] = max(target, self.edge)
                    self.max_target = max(self.max_target, target - ns)
            return target

    src = instrument()
    with (
        patch.multiple(
            lowat,
            plan=plan,
            instrument=lambda: src,
            EXTRA=budget.FIELDS + ["advanced", "charged"],
        ),
        patch.object(transfer, "EXTRA", []),
        patch.multiple(run, summary=boundary.capture, Conditioner=Gate),
    ):
        lowat.acquire(lab, work, plan_file=HERE / "FLIGHT.md")


def extract(work):
    return budget.extract(work, ("flight",))["flight"]


def report(data):
    from hashlib import sha256

    from .transfer import digest

    src = data["sources"]
    check(
        src["plan"] == digest(HERE / "FLIGHT.md")
        and src["eth06/qk_tcp/endpoint.c"] == sha256(instrument().encode()).hexdigest(),
        "source",
    )
    observations = []
    for d, cfg in zip(data["rows"], plan(), strict=True):
        check(d["case"] == cfg, "plan")
        t, r = d["results"]
        m, w, length, s = cfg["mss"], cfg["window"], cfg["size"], int(cfg["arm"])
        check(
            t["begin_snd"] == s == t["target"] == t["final_snd"]
            and t["lowat"] == 0
            and t["begin_cwnd"] == 10
            and w == t["begin_window"],
            "socket",
        )
        check(
            t["mss_start"] == t["mss_end"] == m
            and d["trace"]["unique_B"] == length * 4
            and not d["link"]["dropped_frames"]
            and t["syscalls"] == 4 + t["partial"]
            and t["final_queued"] == 0,
            "delivery",
        )
        check(
            not any(
                p[k]
                for p in (t, r)
                for k in ("rx_dropped", "rx_errors", "rx_missed", "rx_fifo")
            ),
            "nic",
        )
        pred = admission.predict(m, w, length, s)
        observations.append(
            {
                "mss": m,
                "window": w,
                "budget": s,
                "delta": cfg["delta"],
                "stall": cfg["stall"],
                "pred": pred,
                "actual": t["firstbytes"],
                "advanced": t["advanced"],
                "charge": t["charged"],
                "retrans": t["retrans"],
                "probes": t["global_loss_probes"],
                "first_ns": t["first_return"],
            }
        )
    return observations
