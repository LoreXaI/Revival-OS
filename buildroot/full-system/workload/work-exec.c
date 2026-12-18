/* For a dedicated child, after the service has selected its credentials.
 * Ordinary SysV services already inherit from init and need no helper. */
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include "work-class.h"

int main(int argc, char **argv)
{
    if (argc < 3 || argv[2][0] != '/' ||
        (strcmp(argv[1], "ordinary") && strcmp(argv[1], "background"))) {
        fputs("usage: work-exec ordinary|background /path/to/command [args...]\n", stderr);
        return 2;
    }
    if (!strcmp(argv[1], "background") && revival_background() < 0)
        perror("work-exec: retaining inherited priority");
    execv(argv[2], &argv[2]);
    perror("work-exec: execv");
    return 126;
}
