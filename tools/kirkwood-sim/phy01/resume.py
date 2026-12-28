# SPDX-License-Identifier: GPL-3.0-or-later
"""PHY-01 second physical phase. Only sealed public inputs, never a bank client."""
from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
LAB = HERE.parents[2] / "wiki/docs/testing/evidence"
HISTORY = LAB / "phy01"
BASE = "fa5584868267a878c435308a48194b7b20d2193d"
KIT = "c20d25e26c0f3e3da42c28fa927fa3c30cb67957"


def original():
    names = ("phy01/v1/prior.json", "phy01/v1/md.json", "phy01/v1/inventory.json",
             "phy01/v3/register.json", "phy01/v3/scorecard.json", "phy01/transfer-v1/report.json",
             "sim08/v1/score.json", "sim08/v2/scores.json", "sim08/v2/pressure.json")
    pins = {}
    for name in names:
        path = LAB / name
        pin = sha256(path.read_bytes()).hexdigest()
        if not any(row.split() == [pin, path.name] for row in
                   (path.parent / "SHA256SUMS.txt").read_text().splitlines()):
            raise ValueError(name)
        pins[name] = pin
    return pins


def forecast():
    return dict(schema="phy01-resume-1", base=BASE, diag=KIT, inputs=original(),
        fit_allowed=False, unit="boot and session, no independent replications within",
        reference="96, native endpoints, GE0 switched. Preserve v1 priors and original exclusions.",
        ordinary=dict(order=["background", "check", "check+RAM SMB", "check", "idle"],
            requested_settling_s=35, target_each_check_phase_s=40,
            measurements="mdstat KiB/time, both members separately (512 B sectors), system busy excludes idle and iowait, foreground overlap and drain separately",
            hypothesis="Native solo > 10 MiB/s. During sustained GET lower MD rate than both flanks, recovery after drain. No prediction of 10 MiB/s under SMB alone.",
            check="Healthy, same owner and cap, no background change, intact named dose. Bracketed clocks. No mixed effect for isolated GET diluted into a long phase.",
            sim07b="Only for matched v1 sequence and both idle references, use sim07b.forecast with pre-GET samples only. No replacement by concurrent rates.",
            smb="Separate new 1/8/8/1, sealed QD1 RAM 49 MiB, no pooling with previous A2. Both paired contrasts per v1. Default and writes separate.",
            mem="Keep v1 A/A then ABBA. No global cache changes. Record initial residency, amplification and interference independently.",
            cadence="v1 run maxima and multiplicity, at least 4 peaks, 150 and 200 ms. Test time/bytes/index only when changed dose, size or phase breaks aliasing."),
        diag_plan=dict(order=["OFF","ON","OFF"], target_s=[8,12], min_cycles=4,
            scope="Explicit healthy check only, no governor change. No credit for truncated, lost, expired or unanchored records.",
            slow="If native far from cap, test 8 then 16 only with autonomous custody. More limit stops expected at 8 when solo exceeds 8. Separate cause 1 from 3.",
            falsifier="If no cause 1 during covered pauses, do not advance a speed-limit sleep patch for them. Slow polling cannot provide this exclusion.",
            association="Align wake, return, first new work, completion and SMB by clock intervals. If present shift GET by 0.5 s then change READ. Only repeated association supports further work.",
            pressure="Other runnable alone saturates with raid1d. At least three runnable is retrospective only. Do not equate state at MD checks to independent tick samples.",
            gate="No policy promotion. Require repeated physical association and equivalent maintenance progress before separate reversible patch qualification."),
        veto="Existing PHY-01 guards and recovery. No reuse of an exposed veto. Missing identity, overlap or release invalidates the affected inference.")


if __name__ == "__main__":
    print(json.dumps(forecast(), indent=2, sort_keys=True))
