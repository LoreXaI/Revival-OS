# CESA application integration

The [kernel patch register](../docs/cesa-backports.md) records the six CESA backports applied to Linux 6.12.119. The rTorrent and aMule SHA-1 integrations share [the AF_ALG implementation](src/af-alg-sha1.h). Samba's AES-128-CCM integration uses a dedicated GnuTLS build.

## Samba AES-128-CCM

Build GnuTLS 3.8.13 for the target first. The generator verifies the original `lib/nettle/cipher.c` hash and writes an adapted file to a separate GnuTLS build tree. Run these commands from the repository root with a configured GnuTLS build copy in `$gnutls_build` and the original source at `$gnutls_source`.

```sh
python3 cesa/smb-ccm-transform-lab/prepare.py \
  "$gnutls_source/lib/nettle/cipher.c" "$gnutls_build/lib/nettle/cipher.c" \
  --hardware-only --guard-contention --optimized-ccm
make -C "$gnutls_build/lib/nettle" libcrypto.la
make -C "$gnutls_build/lib" libgnutls.la
```

See the [assembly helper](../buildroot/full-system/install-samba-cesa.py) for the application-specific library selection. The backend preserves tag checking and software fallback. The [qualification record](../docs/evidence/v1.0-rc25/README.md) distinguishes physical tests from emulation.
