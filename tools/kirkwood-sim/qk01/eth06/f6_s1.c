// SPDX-License-Identifier: GPL-3.0-or-later
/* Reuse the S1 fixture and independent Nettle result checks. */
#define main original_suite
#include "test.c"
#undef main
int main(int argc, char **argv)
{
    CHECK(argc >= 3);
    batch = BATCH;
    enum provider p = NETTLE_FIXTURE;
    if (!strcmp(argv[1], "host-aesni"))
        p = HOST_AESNI;
    else
        CHECK(!strcmp(argv[1], "nettle"));
    known_answers(p);
    puts("batch_B,message_B,entry,cbc,ecb,cbc_B,ecb_B,max_B,gather_B,inplace_B,workspace_wipe_B,"
         "first_cbc_B,first_ecb_B,last_cbc_B,last_ecb_B,setup,accept,send,recv,close");
    for (int i = 2; i < argc; i++) {
        char *end;
        unsigned long kib = strtoul(argv[i], &end, 10);
        CHECK(end != argv[i] && !*end && kib && kib <= 8192);
        test_length(p, kib * 1024 + 80);
    }
    return 0;
}
