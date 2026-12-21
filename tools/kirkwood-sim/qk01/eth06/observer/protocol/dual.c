// SPDX-License-Identifier: GPL-3.0-or-later
/* Dispatch exactly one role per process. No process owns both deadlines. */
#include <string.h>
#include "health_reader.h"
int guard_irq(int argc, char **argv);
#if defined(HEALTH_FIXTURE) != defined(IRQ_FIXTURE)
#error Mixed fixture / device build
#endif
int main(int argc, char **argv)
{
    if (argc < 2)
        return 2;
    if (!strcmp(argv[1], "health"))
        return health_main(argc-1, argv+1);
    if (!strcmp(argv[1], "irq"))
        return guard_irq(argc-1, argv+1);
    return 2;
}
