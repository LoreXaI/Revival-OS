#!/bin/sh
set -eu
umask 077
unset KCONFIG_CONFIG KCONFIG_AUTOCONFIG KCONFIG_AUTOHEADER KCONFIG_RUSTCCFG CONFIG_
export ARCH=arm SRCARCH=arm srctree="$TREE" KERNELVERSION=6.12.119
export CC LD RUSTC=rustc RUSTDOC=rustdoc BINDGEN=bindgen PAHOLE=pahole
CC=$(head -1 "$BUILD/drivers/net/ethernet/marvell/.mv643xx_eth.o.cmd" |awk '{print $3}')
LD="${CC%gcc}ld"
export CC_VERSION_TEXT=$("$CC" --version | head -1)
mkdir -p netpoll/include/config
cd netpoll
sed -e 's/^# CONFIG_NETCONSOLE is not set$/CONFIG_NETCONSOLE=y/' "$BUILD/.config" >.config
cp "$BUILD/include/config/auto.conf" include/config/auto.conf
"$BUILD/scripts/kconfig/conf" --olddefconfig "$TREE/Kconfig"
"$BUILD/scripts/kconfig/conf" --syncconfig "$TREE/Kconfig"
