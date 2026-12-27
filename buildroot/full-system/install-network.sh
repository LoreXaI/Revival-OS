#!/bin/sh
set -eu

here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
target=$1
firstboot="$here/../../recovery/firstboot-qualification"

install -D -m 0755 "$firstboot/network-start" "$target/sbin/firstboot-network"
install -D -m 0755 "$firstboot/network-event" "$target/etc/revival/network-event-lan"
install -D -m 0644 "$firstboot/network-common" "$target/etc/revival/network-common"
install -D -m 0644 "$here/network-carrier" "$target/etc/revival/network-carrier"
install -D -m 0755 "$here/network-event" "$target/etc/revival/network-event"
install -D -m 0755 "$here/network-native" "$target/usr/libexec/revival/network-native"
install -D -m 0755 "$here/S40revival-network" "$target/etc/init.d/S40revival-network"
