#ifndef ETH06_LISTENER_H
#define ETH06_LISTENER_H
/* SCENARIO: H3 with managed S1 and private bench listener both active.
 * All strings must be immutable and NUL-terminated for the duration.
 * Signature syntax is pid:start_ticks:inode, canonical positive decimals. */
struct listener_config {
    const char *address_hex; /* eight uppercase /proc/net/tcp digits */
    const char *scope;       /* /run/revival-idle.XXXXXX (ASCII alnum suffix) */
    const char *prod;        /* managed master signature */
    const char *listener;    /* private master signature */
    unsigned fd_limit;       /* explicit, per master, 1..LISTENER_FD_LIMIT */
};
enum listener_result { LISTENER_OK = 0, LISTENER_FAIL, CLIENTS_FAIL };
/* rootfd is borrowed. Both checks are mandatory. Never pass AT_FDCWD. */
enum listener_result listener_check(int rootfd, const struct listener_config *cfg);
#endif
