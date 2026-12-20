# Rebuilding the RC25 preview inputs

The prerelease pairs the binary kit with a corresponding-source archive. The Git tag identifies the Revival patches, configuration, integration code and install scripts. Verify the SHA-256 manifests in the release downloads. Build output and intermediate inputs belong in a private working directory.

`bash kit/build-preview-template.sh PREPARED_BUILD_INPUTS NEW_TEMPLATE_EXT4` assembles the LCD Net template once these inputs have been prepared. Use the same ARMv5 glibc ABI throughout the main system. The static rescue Dropbear has its own toolchain.

On the 1.91 candidate, automatic selection keeps the original LCD Net inputs on S0. The reviewed r5 template uses the sanitized GnuTLS build and includes S1 when its dependencies pass verification. Put `--samba-s1` before the two paths to require those inputs, or `--samba-s0` to omit the S1 payload. The [candidate service guide](../../wiki/docs/testing/samba-s1.md) covers the separate runtime override and offline replay.

| Input path | Preparation |
| --- | --- |
| `services/` | TS‑419P+ Buildroot 2025.02.20 output from [build-services.sh](../../buildroot/phase5/build-services.sh), including `images` and `host`. |
| `kernel/` | Linux 6.12.119 with the [TS-419P+ patch series](../../buildroot/board/ts419/patches/linux/) and `kernel/artifacts/linux.config` from the kit. Use the same target toolchain and retain the set of modules installed in `modroot`. |
| `observer/target` and `observer/host` | ARM build and host tools of the [Revival observer package](../../buildroot/package/revival-lan-observer/). The assembler compiles the admin entry points from the checkout. |
| `rtorrent/target`, `rtorrent/libtorrent-cesa.so`, `rtorrent-web/` | ARM rTorrent and Rakshasa libtorrent. Prepare the XML‑RPC bridge with [build-arm.sh](../../apps/rtorrent/web/build-arm.sh) and the libtorrent adaptation with [build.sh](../../apps/rtorrent/cesa/build.sh). |
| `jansson/`, `storage-util/`, `curl-sysroot/` | ARM Jansson headers and library, util-linux storage headers and libraries, and the matching ARM libcurl sysroot. The [application roots](../../apps/) document their consumers. |
| `swupdate/`, `rescue-runtime/` | Build and stage the [SWUpdate 2026.12 verifier](../../buildroot/full-system/swupdate/README.md) and the [ARM maintenance writer](../../kit/README.md#prepare-the-arm-maintenance-runtime). The rescue copy of the runtime is stripped with the ARM toolchain to fit the initramfs limit. Recompute its file manifest after stripping. |
| `panel/` | Qcontrol fan, chassis and A125 builds from [thermal-autonomy](../../buildroot/thermal-autonomy/). Build ethtool 6.14 for ARM with `--disable-netlink --disable-pretty-dump` and static linking. |
| `discovery/` | Verified [Avahi and wsdd2](../../buildroot/full-system/discovery/README.md). |
| `samba/` | Build the [isolated GnuTLS 3.8.13 CCM library](../../cesa/README.md#build-the-gnutls-variant). Strip the library with the ARM toolchain and remove its build-time library search path. Configure the installed Samba utility library `libsamba-util.so.0.0.1` with `PYTHONDIR=/usr/lib/python3.12/site-packages` in the Waf target configuration, keeping Python support disabled. The [CCM installer](../../buildroot/full-system/install-samba-cesa.py) checks the expected hashes in `inputs.sha256`, matching ABI, exports and runtime dependencies. The four manifest names are the stock Samba binary, stock GnuTLS file, isolated GnuTLS path and native LCD Net kernel module as defined in the installer. |

Build the kernel with the configuration in the kit using the timestamp and build identity in [build-direct.sh](../../buildroot/full-system/kernel/build-direct.sh). Retain `zImage`, `vmlinux`, `arch/arm/boot/compressed/vmlinux` and the stripped module tree. The config merges the compact settings with UART1, RTC, XOR and the two LCD Net fragments. The public kernel inputs contain a base DTB. The [per-device guide](v1.0-rc25-preview.1.md) shows how the DTB and boot wrapper are prepared offline.

Build the rescue BusyBox from its exact config using [build-busybox.sh](../../buildroot/full-system/direct-rootfs1/build-busybox.sh) with `--usb-maintenance-uart1`. Rebuild the static Dropbear 2026.94 using the separate ARMv5 musl toolchain configuration tracked in the source materials. The individual rescue inputs carry their own checksums. The root template contains no enrolled trust anchors. Offline provisioning generates the final ext4 identity, the state binding and the keys used by the target NAS.

Use compiler file-prefix maps for the external Jansson, json-c and libblkid builds to record stable source paths in diagnostics. During template assembly the [link metadata checker](../../kit/clean-preview-link-metadata.py) clears the residual build search paths in unreferenced dynamic string-table entries. It verifies that the loader tags, symbol table and version information stay identical.
