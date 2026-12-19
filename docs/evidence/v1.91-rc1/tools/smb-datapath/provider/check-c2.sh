#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Read-only audit of a specific archived C2 build and the extracted r4 root.
set -euo pipefail
export LC_ALL=C
: "${C2:?archived c2-c0-base directory}" "${REPLAY:?successful tx-buffers/verify.sh output}"
(cd "$C2" && sha256sum -c - <<'HASHES'
e6f1dd0846f208efe38330dc95c6bc0ce3b46c450e68a847b108ae424d547d06  .config
2df1393de4a8df2577603eecf9d02db97e45f8dbcae77aec8c599623cce6ed9b  zImage
7c25219c0186714a822db6d9b274cd7888ac63595f4d834e90472f2fcb5678e9  notes
HASHES
)
for option in CCM CTR USER_API_AEAD USER_API_SKCIPHER; do
    grep -Fx "# CONFIG_CRYPTO_$option is not set" "$C2/.config"
done
grep -Fx CONFIG_CRYPTO_DEV_MARVELL_CESA=m "$C2/.config"
cd "$REPLAY/root/lib/modules/6.12.119-lcd-lab-revival-direct-services"
sha256sum -c - <<'HASHES'
c7fbee1d60ef5740d316d4f10321fc4ef15a6dd1acfd7594d864799b74ff53b1  modules.dep
aa6237411d0d68ec73c6ee0eabad387b8431dcbdec7ba322fe8b12ebf57e2078  kernel/crypto/af_alg.ko
5c4a931254fae006e299d8be4d3b80ecda5a0ff69365400138148fa56cc40ca5  kernel/drivers/crypto/marvell/cesa/marvell-cesa.ko
0f11125fa86b1162ed87dc7609e876474e1312666c5123e66d9441c907e5245f  extra/revival/algif_skcipher.ko
HASHES
grep -Fx 'extra/revival/algif_skcipher.ko: kernel/crypto/af_alg.ko' modules.dep
if grep -E '/(algif_aead|ccm)\.ko:' modules.dep; then exit 1; fi
symbols=$(readelf -Ws kernel/drivers/crypto/marvell/cesa/marvell-cesa.ko |
          awk '$7=="UND" && $8 ~ /^crypto_register_/ {print $8}' | sort -u)
printf '%s\n' "$symbols"
[[ $symbols == $'crypto_register_ahash\ncrypto_register_skcipher' ]]
printf '%s\n' 'C2 archive + r4 LCD Lab: retain software for full 8 MiB READ'
