# Source from the lab scripts in an isolated shell.
export ARCH=arm CROSS_COMPILE=${CROSS_COMPILE:?ARM toolchain prefix}
export KBUILD_BUILD_TIMESTAMP='Mon Nov 30 16:28:36 CET 2026'
export KBUILD_BUILD_HOST=lab KBUILD_BUILD_USER=revival KBUILD_BUILD_VERSION=1
export LC_ALL=C
: "${JOBS:=4}"
