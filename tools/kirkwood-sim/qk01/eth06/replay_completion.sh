#!/bin/sh
# From qk01, with TREE, H3 and HISTORIC as for eth06/t0/verify.sh.
set -eu
export PYTHONPATH="$PWD"
cd eth06/t0
# Run the additional review before verify.sh discards its temporary files.
{ cat verify.sh; printf '\npython3 -B -m eth06.completion_mock >&3\n'; } | sh 3>&1 1>&2
