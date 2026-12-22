# SPDX-License-Identifier: GPL-3.0-or-later
# Sourced only after the measured cycles in a disposable guest.
[ "$$" = 1 ] && [ -f /qk-web ] || exit 1
expect() {
    got=0
    selected=$("$tls" observer-cycle "$device" "$address" "$label") || got=$?
    [ "$got" = "$1" ] && [ "$selected" = "$2" ] || {
        echo "WEB_CHECK_FAIL $variant $name $got"
        exit 5
    }
    echo "WEB_CHECK $variant $name"
}
for variant in base shell stat c; do
    set_policy "$variant"
    p="$store/auto-port"
    for name in auto direct-ip low high device; do
        case "$name" in
            auto) line='8443 auto' ;;
            direct-ip) line="8443 $address" ;;
            low) line='1024 eth0' ;;
            high) line='65535 eth1' ;;
            device) line='9443 eth0' ;;
        esac
        echo "$line" >"$p"
        expect 0 "$line $tls_digest"
    done
    for name in small large null newline leading malformed; do
        case "$name" in
            small) echo 1023 ;;
            large) echo 65536 ;;
            null) printf '8443\000\n' ;;
            newline) printf '8443\n\n' ;;
            leading) echo 08443 ;;
            malformed) echo '8443 eth0 extra' ;;
        esac >"$p"
        expect 4 '{"error":"legacy_identity"}'
    done
    echo 8443 >"$p"
    name=mode
    chmod 644 "$p"
    expect 4 '{"error":"legacy_identity"}'
    chmod 600 "$p"
    name=owner
    chown 123:456 "$p"
    expect 4 '{"error":"legacy_identity"}'
    chown 0:0 "$p"
    name=hardlink
    ln "$p" "$store/alias"
    expect 4 '{"error":"legacy_identity"}'
    rm "$store/alias"
    name=symlink
    mv "$p" "$store/real"
    ln -s real "$p"
    expect 4 '{"error":"legacy_identity"}'
    rm "$p"
    mv "$store/real" "$p"
    name=swapped
    echo '9000 eth0' >"$store/temp"
    mv "$store/temp" "$p"
    expect 0 "9000 eth0 $tls_digest"
    name=native
    mkdir "$store/native"
    cp "$store/hostname" "$store/server.crt" "$store/native/"
    echo 9443 >"$store/native/auto-port"
    expect 0 "9443 auto $tls_digest"
    name=native-mode
    chmod 755 "$store/native"
    expect 4 '{"error":"legacy_identity"}'
    rm "$store/native/auto-port" "$store/native/server.crt" "$store/native/hostname"
    rmdir "$store/native"
    name=during
    echo 9001 >"$store/temp"
    cp "/race-$variant" "$tls"
    expect 75 ""
done
set_policy c
rm /usr/libexec/revival-observer/store-read
got=0
selected=$("$tls" observer-cycle "$device" "$address" "$label" 2>/dev/null) || got=$?
[ "$got" = 4 ] && [ "$selected" = '{"error":"legacy_identity"}' ] || exit 6
echo WEB_MISSING_HELPER_REJECTED
