#ifndef ETH06_LISTENER_FD_H
#define ETH06_LISTENER_FD_H
#include <stdint.h>

enum { LISTENER_FD_LIMIT = 1024 };
struct listener_fd_counts {
    unsigned stat_reads;
    unsigned examined;
    unsigned link_reads;
    unsigned confirmed;
};

/* procfd is the borrowed, trusted procfs root, never the pid directory.
 * The caller anchors pid/start, exe, address, port and unique LISTEN inode.
 * Return 0 ONLY for the FD stage. Every other result must halt the caller. */
int listener_fd_check(int procfd, uint32_t pid, uint64_t start, uint64_t inode,
                      unsigned limit, struct listener_fd_counts *out);
#endif
