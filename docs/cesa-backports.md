# CESA backports in RC25

The TS-419P+ Buildroot profile targets Linux 6.12.119 and uses the TDMA path. The six CESA changes are applied in the order below. Upstream references identify where each change originated at the time of qualification.

| Order | Change | Origin |
| --- | --- | --- |
| 1 | Release the DMA cache when setting up a hash request fails | [Haoxiang Li, 23073a888ba1](https://git.kernel.org/pub/scm/linux/kernel/git/herbert/cryptodev-2.6.git/commit/?id=23073a888ba1cea46d025443a946ad19115540f4) |
| 2 | Release DMA padding on setup failure | [Haoxiang Li, e3e30b405e0b](https://git.kernel.org/pub/scm/linux/kernel/git/herbert/cryptodev-2.6.git/commit/?id=e3e30b405e0ba8daf36aef343460d6eae1c6817c) |
| 3 | Release DMA padding when the final request is rejected | [Haoxiang Li, f523d3ccd581](https://git.kernel.org/pub/scm/linux/kernel/git/herbert/cryptodev-2.6.git/commit/?id=f523d3ccd581a31810daabc3f0a3600f77705758) |
| 4 | Submit the final fragment that fills SRAM before the padding operation | [Rosen Penev, series v2 patch 3/8](https://lore-kernel.gnuweeb.org/linux-crypto/20261203020733.260995-1-rosenp%40gmail.com/T/) |
| 5 | Run the outer hash in the manual HMAC finalization path | [Rosen Penev, series v2 patch 4/8](https://lore-kernel.gnuweeb.org/linux-crypto/20261203020733.260995-1-rosenp%40gmail.com/T/) |
| 6 | Adapt HMAC state import to the older shash API | Revival portability backport for patch 5 |

The [active patch files](../buildroot/board/ts419/patches/linux/) preserve upstream attribution. The [Kirkwood qualification](evidence/v1.0-rc25/README.md#cesa-and-application-crypto) covers the backported code on the target hardware.

For each kernel update, check whether the new base already implements these fixes. Revalidate DMA cleanup, full-SRAM finalization, HMAC state and provider loading, and concurrent AF_ALG on the target before removing a covered backport. The portability change can be retired when the base supports the API used by the upstream HMAC change. Apply the same review to application patches when changing their upstream versions.
