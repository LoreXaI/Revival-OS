// SPDX-License-Identifier: GPL-3.0-or-later
/* Use real Samba private encoding + decryption and its GnuTLS reference. */
#include "roundtrip.h"
int main(void)
{
    assert(!gnutls_global_init());
    static const unsigned sizes[] = {
        131072-80, 131073-80, 131088-80, 131120, 135168-144,
        135168-143, 1048575, 1048576, 1048577, 8388608
    };
    for (size_t i = 0; i < sizeof(sizes)/sizeof(sizes[0]); ++i)
        fixture(sizes[i], READ, 0);
    gnutls_global_deinit();
    return 0;
}
