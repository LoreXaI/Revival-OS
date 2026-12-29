/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Keep the published noinline preparer and its independent byte oracle. */
#define main unused_probe_main
#include "probe.c"
#undef main
void RAM(uint8_t *p, const uint8_t *nonce, unsigned start, unsigned bytes)
{
    prepare(p, nonce, start, bytes);
}
void CHECK_LAYOUT(void)
{
    const unsigned blocks[] = {0,1,2,7,8,15,16,17,255,256,257,511,512,513,7679,7680};
    const unsigned edges[] = {1,249,254,255,256,257,65534,65535,65536,16777215,16777216,524293};
    for (unsigned i=0; i<16; i++) {
        for (unsigned j=0; j<12; j++)
            trial(16*blocks[i],j%8,4+4*(i%8),edges[j]);
        if (blocks[i])
            trial(16*blocks[i],3,4,UINT32_MAX-blocks[i]+1);
    }
    REQUIRE(tests == 207);
}
