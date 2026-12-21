/* SPDX-License-Identifier: GPL-3.0-or-later
 * Guest-only equivalent of flock -n FD, separating a busy lock from failure.
 * The inherited open file description stays locked in the parent shell. */
#include <errno.h>
#include <string.h>
#include <sys/file.h>

int main(int argc, char **argv)
{
    if (argc != 2 || (strcmp(argv[1], "8") && strcmp(argv[1], "9")))
        return 2;
    if (!flock(argv[1][0] - '0', LOCK_EX | LOCK_NB))
        return 0;
    return errno == EWOULDBLOCK ? 75 : 2;
}
