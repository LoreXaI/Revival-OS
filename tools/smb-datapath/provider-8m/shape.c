// SPDX-License-Identifier: GPL-3.0-or-later
// Run only the unmodified private size/shape predicate, without a provider.
#include <stdbool.h>
#include <stdio.h>
#include <string.h>

struct nettle_cipher_ctx {
    int ccm_lab_mode;
};
static const char *event;
static size_t observed;

static void ccm_lab_trace(struct nettle_cipher_ctx *ctx, const char *reason, size_t n)
{
    (void)ctx;
    event = reason;
    observed = n;
}

#include "shape.inc"

int main(void)
{
    static const size_t messages[] = {
        0, 1, 15, 16, 17, 32848, 65616, 122960, 131071, 131072, 131073,
        131152, 262224, 1048656, 8388688
    };
    unsigned char nonce[11] = {0}, aad[32] = {0};
    struct nettle_cipher_ctx ctx = {0};
    puts("message_bytes,mode,eligible,trace_callback");
    for (int mode = 0; mode <= 3; mode += 3) {
        ctx.ccm_lab_mode = mode;
        for (size_t i = 0; i < sizeof(messages) / sizeof(*messages); ++i) {
            size_t n = messages[i];
            event = NULL;
            bool ok = ccm_lab_shape(&ctx, nonce, 11, aad, 32, 16, n);
            if (ok != (mode && n <= 131072))
                return 1;
            if (mode && !ok) {
                if (!event || strcmp(event, "shape-fallback") || observed != n)
                    return 2;
            } else if (event) {
                return 3;
            }
            printf("%zu,%d,%d,%s\n", n, mode, ok, event ? event : "-");
        }
    }
    if (ccm_lab_shape(&ctx, NULL, 11, aad, 32, 16, 122960) ||
        ccm_lab_shape(&ctx, nonce, 11, NULL, 32, 16, 122960) ||
        ccm_lab_shape(&ctx, nonce, 10, aad, 32, 16, 122960) ||
        ccm_lab_shape(&ctx, nonce, 11, aad, 31, 16, 122960) ||
        ccm_lab_shape(&ctx, nonce, 11, aad, 32, 15, 122960))
        return 4;
    return 0;
}
