# SPDX-License-Identifier: GPL-3.0-or-later
"""PHY-01 predictions. No acquisition inputs or tuning."""
from hashlib import sha256
import json
from pathlib import Path
from sim07.network import cost
from sim07b.forecast import plan

ROOT = Path(__file__).resolve().parents[1]
def predictions():
    c = cost("tx", 65536)
    old = plan()
    return dict(schema="phy01-prior-1", base="553006a21ad7d46116de42f1863ecd013c34e1dd",
        source_sha256={k:sha256((ROOT/k).read_bytes()).hexdigest() for k in (
            "phy01/freeze.py","sim07/network.py","sim07b/forecast.py","sim07c/gro.py",
            "sim07c/ackclock.py")},
        fit_allowed=False, unit="session, paired contrasts clustered by boot",
        split="Archives for development. New eligible windows for validation only. Later independent boot reserved unobserved before any new fit.",
        tx=dict(profile="96 GE0 switched 1000 full MTU1500 native 32 MiB at 4 MiB/s, 512 writes 64 KiB, timestamps, MSS1448, OFF",
            original_data_segments=c.segments*512, segment_tolerance=1,
            port_irq=c.irqs*512, irq_relative_tolerance=.15,
            worker_ms_per_MiB=c.worker_us*16/1000, network_ms_per_MiB=c.network_us*16/1000,
            worker_target="score process CPU absolute error, global descriptive, independent clocks",
            primary="Ryzen", transfer="i3 separately. Compare endpoint effect incl. NIC and switch port. No statement about CPU count.",
            residual="If same residual definition as SIM07C, zero retransmissions at 19..431, higher incidence at 858..5332. No extrapolation between or beyond bands."),
        clock=dict(profile="Ryzen igb adaptive multivector, pre-GRO no loss, MSS1448. GET 49 MiB QD1 1 MiB. RAM paced is a separate transfer test.",
            cluster_ns=12057, interior_only=True, median_period_us=[190,194],
            group_mode=16, exact_ack_min_fraction=.90, min_groups_of_16=30,
            method="sim07c.ackclock.observed same inclusive holes, ACK between group starts, periods for interior full 16 to next start within READ. Require independent pre-GRO and transmit clocks on same host."),
        raid=dict(prior=old, physical_scope="Healthy RAID1 at 100 ticks/s. Only matched RAM GET encrypted 49x1 QD1. Freeze pre-GET function. Cap vs reported vs logical sectors/s vs both members separate.",
            transfer="Strict SIM07B forecast using background and pre-GET same-cap member mean. Report standalone_ratio separately. Never substitute concurrent speed. No score without coverage."),
        gaps=dict(profile="49x1 MiB QD1. First maximum per contiguous supra-threshold run. 1-based.",
            thresholds_ms=[150,200], period=8, phase="free", min_peaks=4,
            control_periods=list(range(4,13)), draws=19999, seed=7101,
            null="Shuffle intact runs among legal starts uniformly, >=1 low between runs, test max count in one phase, any phase. Adjust across thresholds, windows and periods. Test exact spacing separately. Aliased time/volume until size and pace vary."),
        smb=dict(profile="paired encrypted RAM 49 MiB 8 vs 1 MiB QD1 actual, idle then check, default separate",
            one_vs_eight="earlier first delivery, lower max gap, zero >=500ms, rate ratio >=0.95. Report durations, credits and worker CPU separately."),
        memory=dict(profile="Separate sequential fd, 128 MiB identical cold reader. A/A then ABBA. Composite 208 MiB separate.",
            io_ratio=[.45,.55], worker_direction="lower", elapsed_direction="lower", p95="open",
            guest_composite_savings_percent=dict(worker=[2.67,7.28],elapsed=[2.82,7.23])),
        tcp=dict(profile="MEM04B, equal MSS, 5+5+N and no concurrent ACK freeing. Missing internals unscored.",
            mss_N_payload_budget_first=[[1448,22,46336,48640,48642],[1360,23,44880,47184,47186],[1200,27,44400,46704,46706]],
            D="Only after last payload, no internal stall attributed. Frequency open.",
            B2="Two loss patterns consistent. No timing inference from totals."),
        saturation=dict(profile="Only same SIM07B offers, effective demand and common useful interval. Require rise and fall, terminal drain and progress of both.",
            guest_plateau_MiB_s=dict(smb_rx=28,smb_nfs=47), aggregate_inversion=False,
            decision="Any observed reversal needs paired confirmation above A/A variability in both orders. Single episodes descriptive."))

if __name__ == "__main__":
    print(json.dumps(predictions(),indent=2,sort_keys=True))
