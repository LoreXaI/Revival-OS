#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# QK-01 synthetic two-disk reply patterned on test-storage-health.py.
set -eu
[ "$1 $2 $3 $4" = '-d sat,16 -n standby,90,91' ] || exit 99
shift 4
for disk do :; done
case "$disk" in /dev/sdx|/dev/sdy) ;; *) exit 99 ;; esac
if [ "$#" = 1 ]; then
    echo 'Device is in ACTIVE or IDLE mode'
    exit 0
fi
[ "$# $1 $2 $3 $4 $5 $6" = '7 -H -A -l error -l selftest' ] || exit 99
printf '%s\n' 'SMART overall-health self-assessment test result: PASSED' \
    '  5 Reallocated_Sector_Ct   0x0033   200   200   140    Pre-fail  Always   -       0' \
    '194 Temperature_Celsius     0x0022   118   103   000    Old_age   Always   -       31 (Min/Max 5/48)' \
    '198 Offline_Uncorrectable  0x0030   200   200   000    Old_age   Always   -       0' \
    '197 Current_Pending_Sector  0x0032   200   200   000    Old_age   Always   -       0'
