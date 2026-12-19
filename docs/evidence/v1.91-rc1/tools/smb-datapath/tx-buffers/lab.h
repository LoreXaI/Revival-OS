/* SPDX-License-Identifier: GPL-3.0-or-later */
#ifndef TX_LAB_H
#define TX_LAB_H
#include <stddef.h>
#include <stdint.h>
#include <sys/uio.h>
#include <gnutls/crypto.h>

/* The build extracts the real private type from the pinned Samba header.
 * This is the Linux HAVE_IMMEDIATE_STRUCTURES ABI of the tested smbd. */
typedef struct { uint8_t *data; size_t length; } DATA_BLOB;
typedef struct { uint32_t v; } NTSTATUS;
#define SMB2_SIGNING_KEY_GNUTLS_TYPES 1
#include "signing-key.inc"
#ifdef __arm__
_Static_assert(offsetof(struct smb2_signing_key, blob.length) == 4 &&
               offsetof(struct smb2_signing_key, cipher_algo_id) == 16 &&
               offsetof(struct smb2_signing_key, cipher_hnd) == 20 &&
               sizeof(struct smb2_signing_key) == 24, "unexpected Samba ABI");
#endif
NTSTATUS smb2_signing_encrypt_pdu(struct smb2_signing_key *, struct iovec *, int);
NTSTATUS smb2_signing_decrypt_pdu(struct smb2_signing_key *, struct iovec *, int);
#endif
