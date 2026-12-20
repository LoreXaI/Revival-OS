/* SPDX-License-Identifier: GPL-3.0-or-later */
#ifndef REVIVAL_SAMBA_ABI_H
#define REVIVAL_SAMBA_ABI_H
#include <stddef.h>
#include <stdint.h>
#include <sys/uio.h>
#include <gnutls/crypto.h>

/* Linux HAVE_IMMEDIATE_STRUCTURES. Private type from Samba 4.22.11
 * libcli/smb/smb2_signing.h (Copyright (C) Stefan Metzmacher 2009)
 * GPL version 3 or later. Installation pins the corresponding ELF objects. */
typedef struct { uint8_t *data; size_t length; } DATA_BLOB;
typedef struct { uint32_t v; } NTSTATUS;
#define SMB2_SIGNING_KEY_GNUTLS_TYPES 1
struct smb2_signing_key {
	DATA_BLOB blob;
	uint16_t sign_algo_id;
	union {
#ifdef SMB2_SIGNING_KEY_GNUTLS_TYPES
		gnutls_hmac_hd_t hmac_hnd;
#endif
		void *__hmac_hnd;
	};
	uint16_t cipher_algo_id;
	union {
#ifdef SMB2_SIGNING_KEY_GNUTLS_TYPES
		gnutls_aead_cipher_hd_t cipher_hnd;
#endif
		void *__cipher_hnd;
	};
};
#ifdef __arm__
_Static_assert(offsetof(struct smb2_signing_key, blob.length) == 4 &&
               offsetof(struct smb2_signing_key, cipher_algo_id) == 16 &&
               offsetof(struct smb2_signing_key, cipher_hnd) == 20 &&
               sizeof(struct smb2_signing_key) == 24, "unexpected Samba ABI");
#endif
NTSTATUS smb2_signing_encrypt_pdu(struct smb2_signing_key *, struct iovec *, int);
NTSTATUS smb2_signing_decrypt_pdu(struct smb2_signing_key *, struct iovec *, int);
#endif
