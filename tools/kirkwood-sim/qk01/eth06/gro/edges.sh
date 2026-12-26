#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Emit full, anonymous Linux aggregate counters locally. Drain before reporting.
# The additional snmp read bounds skew. No device access or feature change.
set -eu
for file in snmp netstat snmp
do
    printf 'BEGIN %s\n' "$file"
    cat "/proc/net/$file"
    printf 'END %s\n' "$file"
done
