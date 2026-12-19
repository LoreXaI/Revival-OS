#!/bin/bash
# Checked artifacts from verify-lab.sh, also usable on an earlier local run.
set -euo pipefail
tests=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
artifacts=$(realpath -e -- "${1:?missing artifacts directory}")
python3 "$tests/test-eth00.py" "$artifacts/eth00-off/mv643xx_eth.c"
for diag in 0 1; do
    for stage in eth01 eth02 eth03 eth04; do
        driver=$artifacts/$stage-off/mv643xx_eth.c
        cmp "$driver" "$artifacts/$stage-on/mv643xx_eth.c"
        echo "$stage DIAG=$diag"
        DIAG=$diag TRACE=0 bash "$tests/poll/host.sh" "$driver"
        if [[ $stage == eth02 || $stage == eth03 ]]; then
            trace=$(DIAG=$diag TRACE=1 bash "$tests/poll/host.sh" "$driver")
            echo "trace $trace"
            if [[ $stage == eth02 ]]; then
                reference=$trace
            elif [[ $trace != "$reference" ]]; then
                echo 'Poll trace changed during ETH-03 cleanup' >&2
                exit 1
            fi
        fi
    done
done
python3 "$tests/refill/check.py" "$artifacts"/{eth02,eth03,eth04}-off/mv643xx_eth.c
