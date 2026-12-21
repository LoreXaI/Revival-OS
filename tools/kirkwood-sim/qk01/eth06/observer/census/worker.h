#ifndef SYS01_CENSUS_WORKER_H
#define SYS01_CENSUS_WORKER_H
#include <stdint.h>

/* Borrow procfd. A successful call writes one line, count then socket inodes
 * in LC_ALL=C glob order, to stdout. Reject all output on any caller error. */
int census_fds(int procfd, uint32_t pid, uint64_t start, const char *exe);
#endif
