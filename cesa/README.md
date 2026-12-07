# CESA application integration

The [kernel patch register](../docs/cesa-backports.md) records the six CESA backports applied to Linux 6.12.119. The rTorrent and aMule SHA-1 integrations share [the AF_ALG implementation](src/af-alg-sha1.h). Samba's AES-128-CCM integration uses a dedicated GnuTLS build.

## Samba AES-128-CCM

### 128 KiB offload threshold

The RC25 GnuTLS adapter accepts **up to 128 KiB (131,072 bytes) of SMB message data passed to the CCM transform**, including the SMB headers inside the encrypted message. A message above that size goes through software AES-CCM with authenticated encryption and tag verification. A file-data request of 128 KiB can already cross the threshold once Samba adds its headers. The adapter defines this threshold through `MAX_PAYLOAD` and checks it in `ccm_lab_shape()`. [CCM size constant](src/ccm-batch-fixture.c) · [GnuTLS adapter](smb-ccm-transform-lab/prepare.py)

On the TS-419P+, every data PDU used CESA at 64 and 96 KiB of file data. At 192 KiB, every data PDU used the software fallback. The RC25 retains its current SMB defaults. When reviewing Samba request sizes or updating the adapter, verify the actual transform message length and check the bulk data path separately from control PDUs. [Physical test and measurements](../docs/evidence/protocol-efficiency/samba.md#soglia-aes-ccm-di-128-kib)

### Build the GnuTLS variant

Build GnuTLS 3.8.13 for the target first. The generator verifies the original `lib/nettle/cipher.c` hash and writes an adapted file to a separate GnuTLS build tree. Run these commands from the repository root with a configured GnuTLS build copy in `$gnutls_build` and the original source at `$gnutls_source`.

```sh
python3 cesa/smb-ccm-transform-lab/prepare.py \
  "$gnutls_source/lib/nettle/cipher.c" "$gnutls_build/lib/nettle/cipher.c" \
  --hardware-only --guard-contention --optimized-ccm
make -C "$gnutls_build/lib/nettle" libcrypto.la
make -C "$gnutls_build/lib" libgnutls.la
```

See the [assembly helper](../buildroot/full-system/install-samba-cesa.py) for the application-specific library selection. The backend preserves tag checking and software fallback. The [qualification record](../docs/evidence/v1.0-rc25/README.md) distinguishes physical tests from emulation.
