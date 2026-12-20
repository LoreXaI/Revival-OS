/* SPDX-License-Identifier: GPL-3.0-or-later */
/* QEMU test object only. No AF_ALG driver selection via the host kernel. */
#ifndef OFFLINE_CHECKS
#error "fixture must never be linked into the listener"
#endif
#include "tx.c"

static void cancel_after_first_lot(struct tx *t, size_t op)
{
    (void)op;
    if (t->stats.ecb == 2 && !tx_cancel(t))
        abort();
}

enum outcome fixture_run(struct tx *t, const uint8_t *key)
{
    t->provider = NETTLE_FIXTURE;
    struct faults faults = {0};
    t->test = &faults;
    const char *mode = secure_getenv("ABI_FIXTURE");
    if (mode && !strcmp(mode, "nomem"))
        faults.no_memory = true;
    if (mode && !strcmp(mode, "abort"))
        faults.after = cancel_after_first_lot;
    return tx_read(t, key);
}
