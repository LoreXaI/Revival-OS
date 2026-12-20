/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Separate syscall census, one synthetic READ. No dumping data or secrets. */
#define main run_suite
#include "test.c"
#undef main
int main(void)
{
    test_length(HOST_AESNI, LIMIT);
    return 0;
}
