#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Replay only from a local lab. No mount, SSH, firmware writer or physical target.
set -eu
cd "$(dirname "$0")/.."
R=${1:?absolute path of laboratory}
out=${2:?absolute path of new output, or recorded directory for report}
py="$R/out/smb-191-server/env/bin/python"
build="$R/out/lab-results/grow512-191/build/target2"
case "$R:$out" in /*:/*) ;; *) exit 2;; esac
run() { mod=$1; shift; python3 -B -m "align01.$mod" "$@"; }
case ${3:-report} in
    report)
        # Compare against local records. New boots will have different times.
        run arm report "$R" "$out/arm" | cmp - "$out/guest.json"
        for m in early clean; do
            run arm report "$R" "$out/$m" early | cmp - "$out/guest-$m.json"
        done
        for m in veto fixed; do
            run withdraw report "$R" "$out/$m" | cmp - "$out/guest-$m.json"
        done
        run cache report "$out/cache" "$out/clean" | cmp - "$out/cache.json"
        ;;
    objects)
        mkdir "$out"
        run arm object "$build" "$out/obj" > "$out/object.json"
        run arm object "$build" "$out/obj-early" early > "$out/object-early.json"
        run withdraw object "$build" "$out/obj-fixed" > "$out/object-fixed.json"
        ;;
    boot)
        mkdir "$out"
        for m in arm early veto fixed clean; do
            flags=''
            offsets='0 32'
            case $m in
                arm) run arm build "$R" "$out/$m" ;;
                early) run arm build "$R" "$out/$m" early; flags=early ;;
                veto|fixed) run withdraw "$m" "$R" "$out/$m"; offsets=0 ;;
                clean) run cache build "$R" "$out/$m"; flags=early ;;
            esac
            for off in $offsets; do
                "$py" -B -m align01.arm boot "$R" "$out/$m" "$off"
            done
            case $m in
                arm) run arm report "$R" "$out/$m" > "$out/guest.json" ;;
                early|clean) run arm report "$R" "$out/$m" "$flags" > "$out/guest-$m.json" ;;
                veto|fixed) run withdraw report "$R" "$out/$m" > "$out/guest-$m.json" ;;
            esac
        done
        "$py" -B -m pipeline01.arm.cache "$R" "$out/clean" "$out/cache"
        run cache report "$out/cache" "$out/clean" > "$out/cache.json"
        ;;
    *) exit 2 ;;
esac
