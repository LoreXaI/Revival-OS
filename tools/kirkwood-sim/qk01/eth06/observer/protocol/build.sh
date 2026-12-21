#!/bin/sh
# Build outside the source tree. No installation, staging or connection.
set -eu
cd "$(dirname "$0")"/..
case "${1-}" in
    fixture) mode="-DHEALTH_FIXTURE -DIRQ_FIXTURE -DIRQ_FIXTURE_PID=408";;
    device) mode=;;
    *) exit 2;;
esac
test "$#" -eq 2
case "$2" in /*) ;; *) exit 2;; esac
# Nettle headers and link inputs may be supplied by a cross toolchain.
"${CC:-cc}" -std=c11 -O2 -Wall -Wextra -Werror -pedantic \
    -D_FORTIFY_SOURCE=2 -fstack-protector-strong \
    -DHEALTH_EMBED -DIRQ_EMBED $mode ${CPPFLAGS:-} \
    -Ihealth -Ifd -Ilistener -Iirq \
    health/health.c health/health_reader.c fd/listener_fd.c listener/listener.c \
    irq/irq.c protocol/dual.c -o "$2" ${LDFLAGS:-} ${NETTLE_LIB:--lnettle}
