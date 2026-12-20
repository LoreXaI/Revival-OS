#!/bin/bash
# Userspace regressions additional to the 12 stock ARM926 profiles.
set -euo pipefail
umask 077
export PYTHONDONTWRITEBYTECODE=1
unset PYTHONOPTIMIZE
lab=$(realpath "${1:?lab out/}")
out=$(realpath -m "${2:?new output}")
mkdir "$out"
cd "$(dirname "$0")"/../../../buildroot/full-system
kit=$lab/rc25-raid-public-kit.3kYbdZ
jansson=$kit/publish/storage-source/inputs
prot=storage-protection
cc -std=c11 -O1 -g -fno-omit-frame-pointer -fsanitize=address,undefined -fno-sanitize-recover=all \
    -Wall -Wextra -Werror "$prot/storage-protection.c" -I"$jansson/include" \
    -Wl,-l:libjansson.so.4 -o "$out/protection-asan"
python3 -B "$prot/test-storage-protection.py" "$out/protection-asan" 2>&1 | tee "$out/protection-asan.log"
python3 -B storage-maintenance/test-observation.py 2>&1 | tee "$out/observation.log"
