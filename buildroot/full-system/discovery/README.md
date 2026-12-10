# LAN discovery

Avahi provides IPv4 mDNS and advertises the managed SMB and HTTPS listeners through DNS‑SD. wsdd2 advertises SMB to Windows clients while the managed Samba listener is available. The Revival service uses the selected LAN interface and runs wsdd2 with LLMNR disabled.

## Build the Avahi input

Use the [TS-419P+ Buildroot profile](../../README.md) with Buildroot `2025.02.20` and the Bootlin ARMv5 EABI glibc toolchain. Configure a separate output directory from the same services defconfig. Enable `BR2_PACKAGE_AVAHI` and `BR2_PACKAGE_AVAHI_DAEMON`. Keep `BR2_PACKAGE_AVAHI_AUTOIPD`, `BR2_PACKAGE_AVAHI_DEFAULT_SERVICES` and `BR2_PACKAGE_DBUS` disabled.

From the Revival repository root, set `BUILDROOT_SRC` to the Buildroot directory and `DISCOVERY_OUT` to the configured output directory. Set `BR2_DL_DIR` to the cache used by the services build.

```sh
make -C "$BUILDROOT_SRC" O="$DISCOVERY_OUT" BR2_EXTERNAL="$PWD/buildroot" \
  BR2_DL_DIR="$BR2_DL_DIR" olddefconfig
make -C "$BUILDROOT_SRC" O="$DISCOVERY_OUT" BR2_EXTERNAL="$PWD/buildroot" \
  BR2_DL_DIR="$BR2_DL_DIR" avahi \
  AVAHI_MAKE_OPTS=servicedir=/run/revival-discovery/services
export REVIVAL_DISCOVERY_TARGET="$DISCOVERY_OUT/per-package/avahi/target"
```

The runtime contains Avahi `0.8` with the patches from Buildroot, libdaemon `0.14` and Expat `2.10.0`. Retain the package hashes, source archives and Buildroot patches alongside the `LICENSE` files for Avahi and libdaemon (LGPL‑2.1-or-later) and `COPYING` for Expat (MIT). [Avahi release](https://github.com/avahi/avahi/releases/tag/v0.8)

## Build the wsdd2 input

Use the OpenWrt mirror archive of wsdd2 commit `b676d8ac8f1aef792cb0761fb68a0a589ded3207`. Set `WSDD_ARCHIVE` to the downloaded archive path, `WSDD_SOURCE` to a new source directory and `ARM_HOST_BIN` to the `host/bin` directory from the services build. [OpenWrt source archive](https://sources.openwrt.org/wsdd2-2023.12.21~b676d8ac.tar.zst)

```sh
printf '%s  %s\n' f91c011746cab42dbc638f2c049d4be2e882b220adca7ba88c6d14fd2d0c3e7e \
  "$WSDD_ARCHIVE" | sha256sum -c -
mkdir -- "$WSDD_SOURCE"
tar --zstd -xf "$WSDD_ARCHIVE" --strip-components=1 -C "$WSDD_SOURCE"
"$ARM_HOST_BIN/arm-linux-gcc" -Os -Wall -Wextra -Wl,--build-id \
  "$WSDD_SOURCE/wsdd2.c" "$WSDD_SOURCE/wsd.c" "$WSDD_SOURCE/llmnr.c" \
  -o "$WSDD_SOURCE/wsdd2"
export REVIVAL_WSDD2_BINARY="$WSDD_SOURCE/wsdd2"
```

Retain the source archive and its `LICENSE`. The notices in the compiled sources grant GPL‑3.0-or-later. [Source commit](https://github.com/Netgear/wsdd2/commit/b676d8ac8f1aef792cb0761fb68a0a589ded3207)

Pass the two exported variables to the [root assembly script](../build-ext4-root.sh). It verifies ELF compatibility and dependencies while staging the Discovery services. The target kernel needs IPv4 multicast support for the [isolated QEMU integration test](test-discovery-qemu.py) and for LAN discovery on the NAS.
