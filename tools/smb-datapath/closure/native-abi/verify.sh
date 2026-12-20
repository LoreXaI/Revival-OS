#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
set -euo pipefail
cd "$(dirname "$0")"
: "${QEMU:?qemu-arm}"
unset LD_LIBRARY_PATH LD_PRELOAD REVIVAL_CCM_LAB REVIVAL_CCM_TRACE REVIVAL_SMB_TX REVIVAL_SMB_TX_LOG ABI_FIXTURE
bash build.sh
# Listener DSO with the mode absent must preserve Samba and make no provider selection.
"$QEMU" -cpu arm926 -L "$REPLAY/root" \
    -E LD_LIBRARY_PATH=/usr/lib/revival/samba-cesa:/usr/lib:/usr/lib/samba:/lib \
    -E LD_PRELOAD="$O/tx-native.arm.so:/usr/lib/revival/samba-cesa/libgnutls.so.30" \
    -E REVIVAL_CCM_LAB=software "$O/shapes.arm"
for kib in 32 120; do
    for scenario in ok nomem abort; do
        logfile="$O/$kib-$scenario.csv"
        install -m 600 /dev/null "$logfile"
        bin=shapes
        if [[ $scenario == abort ]]; then bin=abort; fi
        "$QEMU" -cpu arm926 -L "$REPLAY/root" \
            -E LD_LIBRARY_PATH=/usr/lib/revival/samba-cesa:/usr/lib:/usr/lib/samba:/lib \
            -E LD_PRELOAD="$O/tx-fixture.arm.so:/usr/lib/revival/samba-cesa/libgnutls.so.30" \
            -E REVIVAL_CCM_LAB=software -E REVIVAL_SMB_TX="native$kib" \
            -E REVIVAL_SMB_TX_LOG="$logfile" -E ABI_FIXTURE="$scenario" "$O/$bin.arm"
    done
done
python3 -B test_evidence.py
python3 -B evidence.py "$O"
