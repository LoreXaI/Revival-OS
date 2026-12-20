// SPDX-License-Identifier: GPL-3.0-or-later
/* BUS-01 sustained confirmation. Same timed loop, fixed working set.
 * Keep the original probe's accepted arguments and short tests intact. */
#define main short_probe_entry
#include "probe.c"
#undef main

int main(int argc, char **argv)
{
    if (argc == 5 && !strcmp(argv[2], "8192") && !strcmp(argv[3], "512")) {
        unsigned seed = number(argv[4], 65535);
        if (seed) {
            if (!strcmp(argv[1], "read")) return probe(READ_WORDS, argv[1], 8192, 512, seed);
            if (!strcmp(argv[1], "copy")) return probe(COPY, argv[1], 8192, 512, seed);
            if (!strcmp(argv[1], "write")) return probe(WRITE, argv[1], 8192, 512, seed);
        }
    }
    fputs("Usage: sustain read|copy|write 8192 512 SEED\n", stderr);
    return EXIT_FAILURE;
}
