# SPDX-License-Identifier: GPL-3.0-or-later
"""Relink only the vetted, position-independent helper from each H3 module."""
import hashlib
import re
import subprocess as sp

MODULES = {
    'REF': '017fd7f2f4536cc85999a25dcfb543bb4effbc64737bba65c945603f5e0de073',
    'C4': 'ec36bd659e35f6daae067df0260eb43bbebb4c3763a7d62a557fa961d97ed062',
    'LDMIA': 'f0c88ebc429789028ccc377d7a8c728cb8c64af87a254ed7ece925d5bdd9016e',
    'BITMAP': 'b4f0c79f8dac8a1227a06fdeb5758b384fd5936d653f9285f9d360b8b8a52d55',
}
# The two MEM-04C vmlinux-96 function fingerprints.
BODIES = {
    '__bitmap_equal': '7e4a9441aeb3618cce783a481d235773dcc63e2076ea2c4d6984b4d981d6269b',
    'reference': '63127aed706bc12c3477f4fbf4722ba28edf6ffa7f567a3f815f8fc279a6fcde',
}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def inspect(od, path, *args):
    return sp.check_output([od, '-j', '.text', *args, path], text=True, timeout=15)


def body(od, path, symbol):
    text = inspect(od, path, '-d', '--disassemble=' + symbol)
    rows = re.findall(r'^\s*([0-9a-f]+):\s+([0-9a-f]{8})\s', text, re.M)
    if not rows:
        raise ValueError(symbol)
    start = int(rows[0][0], 16)
    if any(int(addr, 16) != start+i*4 for i, (addr, _) in enumerate(rows)):
        raise ValueError('non-contiguous body')
    return start, [int(word, 16) for _, word in rows]


def raw(words):
    return b''.join(word.to_bytes(4, 'little') for word in words)


def extract(od, variant, path, work):
    start, words = body(od, path, 'raid1_different')
    rel = inspect(od, path, '-r')
    allowed = {'memcmp': 'counted'}
    if variant == 'BITMAP':
        allowed['__bitmap_equal'] = '__bitmap_equal'
    calls = {}
    for address, kind, symbol in re.findall(r'^([0-9a-f]+)\s+(\S+)\s+(\S+)', rel, re.M):
        offset = int(address, 16) - start
        if not 0 <= offset < len(words)*4:
            continue
        if (kind != 'R_ARM_CALL' or offset % 4 or words[offset//4] != 0xebfffffe
                or symbol not in allowed or offset in calls):
            raise ValueError((symbol, offset))
        calls[offset] = allowed[symbol]
    if sorted(calls.values()) != sorted(allowed.values()):
        raise ValueError(calls)
    asm = ['.syntax unified', '.text', '.arm', '.align 2', '.global raid1_different',
           '.type raid1_different,%function', 'raid1_different:']
    for i, word in enumerate(words):
        asm.append('bl ' + calls[i*4] if i*4 in calls else f'.inst 0x{word:08x}')
    asm.extend(['.size raid1_different,.-raid1_different', '.section .note.GNU-stack,"",%progbits'])
    (work / 'helper.S').write_text('\n'.join(asm)+'\n')
    return words, calls


def verify(od, binary, words, calls):
    base, linked = body(od, binary, 'raid1_different')
    if len(linked) != len(words):
        raise ValueError('length')
    symbols = inspect(od, binary, '-t')
    for i, word in enumerate(linked):
        offset = 4*i
        if offset not in calls:
            if word != words[i]:
                raise ValueError('different machine code')
            continue
        # ARM-state BL target, signed 24-bit displacement in words from PC+8.
        delta = ((word & 0xffffff) ^ 0x800000) - 0x800000
        target = base + offset + 8 + 4*delta
        if word >> 24 != 0xeb or not re.search(
                rf'^{target:08x}\s+.*\s{calls[offset]}$', symbols, re.M):
            raise ValueError(('call target', offset))
    for symbol, pin in BODIES.items():
        if digest(raw(body(od, binary, symbol)[1])) != pin:
            raise ValueError(('generic function', symbol))
    return dict(helper_sha256=digest(raw(words)), bytes=4*len(words), calls=calls)
