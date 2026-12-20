#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Reuse the frozen Revival formatter, counter loop and KAT, TX only."""
from hashlib import sha256
from pathlib import Path
import sys

source = Path(__file__).resolve().parents[4] / "cesa/src/ccm-batch-fixture.c"
data = source.read_bytes()
if sha256(data).hexdigest() != 'd86de7d70319dcc89dfc24e81961c9e2b4ba6566bfe404edab9024fee7cbcd39':
    sys.exit('unexpected ccm-batch-fixture.c')
code = data.decode('ascii')


def span(start, end):
    return code[code.index(start):code.index(end, code.index(start))]


# Retain the exact 64-byte MAC prefix, including the full unpadded length.
# The historical offset / BLOCK becomes the absolute stream index.
counter = span('    for (size_t offset = 0; offset < padded;', '    return encrypt_blocks(pair->ecb')
if counter.count('offset / BLOCK') != 1:
    sys.exit('unexpected counter loop')
path = Path(sys.argv[1])
(path / 'format.h').write_text(
    span('static void put_u32', '/* This accepts only') +
    """static void prefix(uint8_t *mac_input, const uint8_t *nonce, const uint8_t *aad, size_t length)
{
    size_t aad_blocks = block_round(2 + AAD);
""" + span('    mac_input[0] =', '    unsigned char *body =') +
    """}

static void counters(uint8_t *stream, const uint8_t *nonce, size_t first, size_t padded)
{
""" + counter.replace('offset / BLOCK', 'first + offset / BLOCK') +
    """}
""")
(path / 'vector.h').write_text(span('    /* FIPS CAVS vector', '    struct cipher_pair pair ='))
