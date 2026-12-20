#!/usr/bin/env python3
"""Offline worksheet generator only. No devices or network required."""
import argparse
import csv
from itertools import product
import sys

BASE = "R0"
LOADS = ("upload", "download-ack", "bidir", "light")
MIX = ("SMB", "SMB+NFS8", "SMB+NFS-free", "SMB+two-clients")
FIELDS = """step image compare stack load replicate order provider_requested provider_data
provider_control fallback_data_bytes read_B message_B samba_version samba_sha256
gnutls_version gnutls_sha256 backend_sha256 config_sha256 build_commit zImage_sha256
notes_sha256 dtb_sha256 module_set_sha256 probes boot_id_alias clock window_s mtu
rx_coal_us tx_coal_us rx_ring md_state ge0 ge1 cache_before offered_B completed_B
smb_B nfs_B mac_rx_frames mac_rx_good_bytes rx_descriptors skb_count irq_eth
irq_sata irq_cesa polls rx_failed_refill rx_drop rx_overrun tcp_retrans
worker_cpu_ms worker_peak_rss_KiB worker_peak_pss_KiB nas_busy_ms memavail_min_KiB
pause_max_ms p95_ms p99_ms worst_ms dashboard_p95_ms dashboard_n digest_expected
digest_observed compatibility residual_tests stop_reason missing_reason evidence_sha256""".split()


def plan(screen, selected, repeat):
    steps = [BASE, "R1"] if screen else [BASE, "ETH-H", "R1"]
    if selected == "R1B":
        steps.append("R1B")
    if not screen:
        steps += steps[-2::-1]
    result = []
    for i, image in enumerate(steps, 1):
        for load, rep in product(LOADS, range(1, 4)):
            result.append([i, image, "screen" if screen else "driver", "fixed", load, rep, ""])
    if selected:
        for image in ([selected, BASE] if repeat and selected != BASE else [selected]):
            if steps[-1] != image:
                steps.append(image)
            for load, rep in product(MIX, range(1, 5)):
                order = ("fixed", "B") if rep in (1, 4) else ("B", "fixed")
                for k, stack in enumerate(order, 1):
                    result.append([len(steps), image, "Samba", stack, load, rep, k])
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--screen", action="store_true")
    cli.add_argument("--selected", choices=[BASE, "ETH-H", "R1", "R1B"])
    cli.add_argument("--tx-shift", action="store_true")
    a = cli.parse_args()
    if (a.screen and a.selected) or (a.tx_shift and not a.selected):
        cli.error("screening cannot select a winner, TX check needs a selection")
    writer = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
    writer.writerow(FIELDS)
    for row in plan(a.screen, a.selected, a.tx_shift):
        writer.writerow(row + [""] * (len(FIELDS) - len(row)))
