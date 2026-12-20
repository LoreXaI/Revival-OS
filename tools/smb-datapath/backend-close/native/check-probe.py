#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Validate one probe result on stdin. The operator must also require exit 0."""
import json
import sys


def require(condition, label):
    if not condition:
        sys.exit("STOP " + label)


def unique(items):
    values = dict(items)
    require(len(values) == len(items), "duplicate fields")
    return values


def main():
    _, provider, kib, stage = sys.argv
    require(kib in ('32', '120'), 'batch')
    size = int(kib) * 1024
    length = {'kat': 32, 'edge': 131073, 'full': 8388688}[stage]
    cbc, ecb = {'marvell': ('mv-cbc-aes', 'mv-ecb-aes'),
                'host-aesni': ('cbc-aes-aesni', 'ecb-aes-aesni'),
                'nettle': ('-', '-')}[provider]
    r = json.load(sys.stdin, object_pairs_hook=unique)
    require(r['ok'] is True and r['reason'] == 'verified', 'verdict')
    require((r['stage'], r['requested'], r['batch_B'], r['message_B']) ==
            (stage, provider, size, length), 'identity')
    require((r['bound_cbc'], r['bound_ecb']) == (cbc, ecb), 'drivers')
    for field in ('bytes_ok', 'tag_ok', 'sha256_ok', 'sealed'):
        require(r[field] == 1, field)
    for field in ('bind_errno', 'tx_errno', 'budget_errno'):
        require(r[field] == 0, field)
    padded = ((length + 15) // 16) * 16
    kernel = provider != 'nettle'
    for mode, extra in [('cbc', 64), ('ecb', 16)]:
        n = padded + extra
        count = (n + size - 1) // size
        require(r[mode] == count and r[mode + '_B'] == n, mode)
        require(r['first_' + mode + '_B'] == min(size, n), 'first lot')
        require(r['last_' + mode + '_B'] == n - (count - 1) * size, 'last lot')
        for field in ('sndbuf', 'rcvbuf'):
            v = r[mode + '_' + field]
            require(v >= size if kernel else v == 0, 'socket budget')
    lots = r['cbc'] + r['ecb'] if kernel else 0
    require(r['accept'] == r['send'] == r['recv'] == lots, 'traffic')
    require(r['setup'] == 6*kernel and r['budget_calls'] == 4*kernel and
            r['close'] == lots + 2*kernel, 'key and op descriptors')
    require(r['gather_B'] == length == r['inplace_B'] and
            r['heap_wipe_B'] == size + 32 and r['max_B'] == min(size, padded + 64), 'memory')
    require(r['end_ns'] - r['start_ns'] == r['wall_ns'] > 0, 'interval')
    for field in ('tx_user_us', 'tx_system_us', 'thread_cpu_ns', 'tx_minflt', 'tx_majflt',
                  'verify_wall_ns', 'verify_cpu_ns', 'peak_pre_kib', 'peak_post_kib'):
        require(type(r[field]) is int and r[field] >= 0, field)
    print('PASS', provider, kib, stage)


if __name__ == '__main__':
    main()
