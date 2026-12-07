#!/bin/sh
set -eu
[ "$#" -eq 2 ]
root=$(realpath -e -- "$1")
cc=$2
[ "$root" != / ]
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
stage=$(mktemp -d)
trap 'rmdir "$stage"' EXIT

for helper in enter storage completed; do
    "$cc" -std=c11 -O2 -Wall -Wextra -Werror "$here/$helper.c" -o "$stage/$helper"
    install -D -m 0755 "$stage/$helper" "$root/usr/libexec/revival/amule/$helper"
    unlink "$stage/$helper"
done
install -D -m 0755 "$here/configure-in-jail" "$root/usr/libexec/revival/amule/configure-in-jail"
install -D -m 0755 "$here/revival-amule" "$root/usr/sbin/revival-amule"
install -D -m 0755 "$here/S54revival-amule" "$root/etc/init.d/S54revival-amule"
install -D -m 0755 "$here/config-adapter" "$root/usr/libexec/revival/config/adapters/amule"
install -D -m 0644 "$here/domain.json" "$root/usr/libexec/revival/config/domains/amule.json"
install -D -m 0644 "$here/policy.sh" "$root/usr/lib/revival/amule-policy.sh"
install -D -m 0644 "$here/defaults.tsv" "$root/etc/revival/amule-defaults.tsv"

account='revival-amule:x:454:454:Revival aMule:/nonexistent:/bin/false'
group='revival-amule:x:454:'
if ! grep -Fxq "$account" "$root/etc/passwd"; then
    ! awk -F: '$1=="revival-amule" || $3==454 {collision=1} END {exit !collision}' "$root/etc/passwd" || exit 1
    printf '%s\n' "$account" >> "$root/etc/passwd"
fi
if ! grep -Fxq "$group" "$root/etc/group"; then
    ! awk -F: '$1=="revival-amule" || $3==454 {collision=1} END {exit !collision}' "$root/etc/group" || exit 1
    printf '%s\n' "$group" >> "$root/etc/group"
fi
if ! grep -q '^revival-amule:' "$root/etc/shadow"; then
    printf '%s\n' 'revival-amule:!:0:0:99999:7:::' >> "$root/etc/shadow"
fi
