# SPDX-License-Identifier: GPL-3.0-or-later
"""Shared PCIe path of the TS-419P+ on REF 96. Opt-in, no fitted coefficients."""
from dataclasses import dataclass
from math import isfinite

from . import E, check, dump, read, sha

PROFILE = E / "mem04c-pcie/v1/pcie.json"
PIN = "3e629859718d6aeaa7eefd52ff5cd6f880af4fd2a222afbcdc088179ab2a2d26"
ROOT = "0000:00:01.0"
ENDPOINT = "0000:01:00.0"
MIB = 1 << 20


def validate(record):
    """Check capabilities, negotiated state and sysfs separately on both ends."""
    lines = record["lines"]
    check(lines[0] == f"pcie_topology verified {ROOT} {ENDPOINT} sata_mv"
          and lines[-2:] == ["pcie_topology verified_after", "pcie_rc 0"], "route")
    for addr, device, width, supported in ((ROOT, 0x6282, 1, 128),
                                           (ENDPOINT, 0x7042, 4, 256)):
        port = record["ports"][addr]
        check(int(port["vendor"], 16) == 0x11ab and int(port["device"], 16) == device, "id")
        for field, value in (("current_link_speed", "2.5 GT/s PCIe"),
                             ("current_link_width", 1), ("max_link_width", width)):
            check(lines.count(f"pcie {addr} {field} read {value}") == 1, field)
        values = {}
        for field in ("lnksta", "lnkcap", "devcap", "devctl"):
            key = f"{field}={port[field]}"
            check(sum(line.startswith(f"pcie {addr} capability ") and key in line.split()
                      for line in lines) == 1, field)
            values[field] = int(port[field], 16)
        status, cap = values["lnksta"], values["lnkcap"]
        check(status & 15 == port["speed_code"] == cap & 15 == 1, "Gen1")
        check((status >> 4) & 63 == port["lanes"] == 1 and (cap >> 4) & 63 == width, "width")
        check(128 << (values["devcap"] & 7) == port["MPSS_B"] == supported, "MPSS")
        check(128 << ((values["devctl"] >> 5) & 7) == port["MPS_B"] == 128, "MPS")
        check(128 << ((values["devctl"] >> 12) & 7) == port["MRRS_B"] == 512, "MRRS")
    return Link(record["ports"][ENDPOINT]["lanes"], record["ports"][ENDPOINT]["MPS_B"])


@dataclass(frozen=True)
class Link:
    lanes: int
    mps_B: int

    @property
    def decoded_B_s(self):
        return 2_500_000_000 * self.lanes // 10  # Gen1, 8b/10b

    def ceiling(self, payload_B, overhead_B):
        """Two full healthy copies, both DMA writes towards host, no other traffic."""
        check(type(payload_B) is int and 0 < payload_B <= self.mps_B and not payload_B % 4,
              "payload")
        check(overhead_B in (20, 24, 28), "overhead")
        return self.decoded_B_s / MIB * payload_B / (payload_B + overhead_B) / 2

    def project(self, cpu_ms_MiB, payload_B=128, overhead_B=24):
        check(isfinite(cpu_ms_MiB) and cpu_ms_MiB > 0, "cost")
        cpu = 1000 / cpu_ms_MiB
        bus = self.ceiling(payload_B, overhead_B)
        return dict(cpu_only_MiB_s=cpu, link_only_MiB_s=bus, upper_MiB_s=min(cpu, bus))


def profile96():
    check(sha(PROFILE) == PIN, "profile")
    return validate(read(PROFILE))


def compare(before_ms, after_ms, target_MiB_s, payload_B=128, overhead_B=24):
    """Conditional upper bounds. No claim that spare cycles reach a service."""
    link = profile96()
    before, after = [link.project(c, payload_B, overhead_B) for c in (before_ms, after_ms)]
    check(isfinite(target_MiB_s) and 0 < target_MiB_s <= min(
        before["upper_MiB_s"], after["upper_MiB_s"]), "unreachable target")
    return dict(before=before, after=after, target_MiB_s=target_MiB_s,
                cpu_saved_pct=100 * (1 - after_ms / before_ms),
                upper_rate_change_pct=100 * (after["upper_MiB_s"] / before["upper_MiB_s"] - 1),
                freed_cpu_points=(before_ms - after_ms) * target_MiB_s / 10)


def windows(link):
    """Retrospective use of measured sector counts, independently of logical dose."""
    file = PROFILE.with_name("windows.json")
    check(sha(file) == "d583e00b2f98baaa5394869fbbec580cccb59ada21f4c0fcc45cf57aaec46ebd",
          "historical windows")
    result = {}
    for tag, record in read(file)["sources"].items():
        t = record["total"]
        transferred = sum(t["sectors"]) / 2048 / t["span"]
        result[tag] = dict(logical_MiB_s=t["logical"] / t["span"],
                           payload_MiB_s=transferred,
                           cpu_ms_MiB=t["busy_ms"] / t["logical"],
                           decoded_pct=100 * transferred * MIB / link.decoded_B_s,
                           at_128_20_pct=50 * transferred / link.ceiling(128, 20))
    return result


def report():
    link = profile96()
    return dict(historical=windows(link), profile_sha256=PIN, decoded_B_s=link.decoded_B_s,
                logical_no_TLP_MiB_s=link.decoded_B_s / MIB / 2,
                assumptions=[dict(payload_B=p, overhead_B=h,
                                  logical_MiB_s=link.ceiling(p, h),
                                  share_at_78_04_pct=7804 / link.ceiling(p, h))
                             for p in (64, 128) for h in (20, 24, 28)],
                illustrative_15pct_at_32=compare(12.768, 12.768 * .85, 32))


if __name__ == "__main__":
    print(dump(report()), end="")
