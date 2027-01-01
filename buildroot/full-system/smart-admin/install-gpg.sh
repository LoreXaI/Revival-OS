#!/bin/sh
# ARM926 lab. New GnuPG inputs remain separate from the SMART-ADMIN verifier.
#   sh install-gpg.sh --prepare NEW_INPUTS             (host, explicit HTTPS)
#   sh install-gpg.sh NEW_INPUTS OVERLAY               (after install-verifier.sh)
#   sh install-gpg.sh --check NEW_INPUTS VERIFIER NEW_TEST_DIR
# The last two modes are offline. Debs are never installed on the host. The
# pinned digest list comes from Debian trixie armel Packages.xz (2026-11-21,
# d5de45b78321fc3c9da4b58d073478f71017b0830a7f88b869298b0f92470c49).
set -eu
umask 077
export LC_ALL=C

prepare() {
    mkdir -- "$1"
    cd "$1"
    while read -r sha name; do
        file=${name##*/}
        curl -q --proto '=https' --max-time 30 --fail --silent --show-error \
            "https://deb.debian.org/debian/$name" -o "$file"
        echo "$sha  $file" | sha256sum -c -
        dpkg-deb -x "$file" deps
    done <<'PACKAGES'
1def5b99967b69810ac9728f16cc0211ced3b4c66ab6bc45a235c497de1e25ba pool/main/g/gnupg2/gpg_2.4.7-21+deb13u1+b5_armel.deb
eedcf902dd1b2cae2bdfe29b03e066e1822084550b2cf46155264d5247887d1a pool/main/liba/libassuan/libassuan9_3.0.2-2_armel.deb
a8196df15ce50db6bad576084e40bdba45b767ed2041bc75307acc61d86b2caa pool/main/n/ncurses/libtinfo6_6.5+20250216-2_armel.deb
4993267f75b2eb1c1f8211ad226ece718767d977ffa164e9ee3e738196d15064 pool/main/n/npth/libnpth0t64_1.8-3_armel.deb
b6dbc299d2ed267e93e17ed3108f767b3bbf2a00664802577c1f9329e4ee5dbc pool/main/r/readline/libreadline8t64_8.2-6_armel.deb
PACKAGES
}

stage() {
    src=$(realpath -e "$1")
    dest=$(realpath -e "$2")
    [ "$dest" != / ] && [ -d "$dest" ] || exit 2
    cd "$src"
    sha256sum -c - <<'SUM'
eb8e92d0dbe68f268a719297c3a1da92fe6507e0c2736845791445ab1a47adcf  deps/usr/bin/gpg
3a8fa0d176832da03f94c884c28d707737d00c02b09abd58e2b5376649c2dc96  deps/usr/lib/arm-linux-gnueabi/libassuan.so.9
ef9176987e14fb9fc1b7b7f1db575fd95e9fe8ec1c5b5437f0b7c618e02feb7c  deps/usr/lib/arm-linux-gnueabi/libnpth.so.0
746cc293f9be83c4d1f48558b6e87f4710804790bb0400be7f21ffd1d3ba7e33  deps/usr/lib/arm-linux-gnueabi/libreadline.so.8
bce0ae264f19c8c881537a205cabb461fc042bc93071e6dd97c44ca77e11ce32  deps/usr/lib/arm-linux-gnueabi/libtinfo.so.6
SUM
    # Reuse H3 libsqlite3 and libz, plus the verifier's pinned libraries.
    for so in libbz2.so.1.0 libgcrypt.so.20 libgpg-error.so.0; do
        test -f "$dest/usr/lib/$so"
    done
    libs='libassuan.so.9 libnpth.so.0 libreadline.so.8 libtinfo.so.6'
    docs='gpg libassuan9 libnpth0t64 libreadline8t64 libtinfo6'
    set -- bin/gpg
    for so in $libs; do set -- "$@" "lib/$so"; done
    for pkg in $docs; do set -- "$@" "share/doc/$pkg/copyright"; done
    for file do
        test ! -e "$dest/usr/$file" && test ! -L "$dest/usr/$file" || exit 1
    done
    install -Dm755 deps/usr/bin/gpg "$dest/usr/bin/gpg"
    for so in $libs; do
        install -Dm755 "deps/usr/lib/arm-linux-gnueabi/$so" "$dest/usr/lib/$so"
    done
    for pkg in $docs; do
        install -Dm644 "deps/usr/share/doc/$pkg/copyright" "$dest/usr/share/doc/$pkg/copyright"
    done
}

# Measure comparable standalone overlays. Includes copyright notices and key
# material. This is not a prediction of the compressed whole firmware size.
measure() (
    cd "$1"
    bytes=$(find usr -type f -printf '%s\n' | awk '{n+=$1} END{print n}')
    tar --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner --format=gnu -cf ../"$1".tar usr
    gzip -n -9 -c ../"$1".tar >../"$1".gz
    xz -T1 -6 -c ../"$1".tar >../"$1".xz
    printf '%s files=%s gzip=%s xz=%s\n' "$1" "$bytes" "$(wc -c <../"$1".gz)" "$(wc -c <../"$1".xz)"
)

arm() {
    name=$1; shift
    "$QEMU" -cpu arm926 -L "$ROOTFS" -E LD_LIBRARY_PATH="$base/usr/lib" "$base/usr/bin/$name" "$@"
}
gpg_arm() {
    arm gpg --no-options --batch --homedir "$PWD/home" --no-autostart --no-auto-key-retrieve \
        --trust-model always "$@"
}

check() {
    : "${QEMU:?}" "${ROOTFS:?}"
    here=$(dirname "$(realpath -e "$0")")
    inputs=$(realpath -e "$1")
    verifier=$(realpath -e "$2")
    mkdir -- "$3"
    cd "$3"
    mkdir verifier combined single home
    sh "$here/install-verifier.sh" "$verifier" "$PWD/verifier"
    cp -a verifier/usr combined/
    sh "$here/install-gpg.sh" "$inputs" "$PWD/combined"
    (cd combined && tar --exclude=usr/bin/gpgv --exclude=usr/share/doc/gpgv -cf ../single.tar usr)
    tar -xf single.tar -C single
    for overlay in verifier combined single; do measure "$overlay"; done
    base=$PWD/single
    key=$base/usr/share/revival/smartmontools.gpg
    fpr=DEC7AE47968B7C875947F2A9EA74AB25721042C5
    gpg_arm --no-keyring --with-colons --import-options show-only --dry-run --import "$key" >inspect
    awk -F: -v f="$fpr" '$1=="pub"{n++;t=$7} $1=="fpr"{p=$10}
        END{if(n!=1 || p!=f || t!=1924991999) exit 1}' inspect
    gpg_arm --no-keyring --import-options import-export,import-minimal --output "$PWD/canonical.gpg" --import "$key"
    key=$PWD/canonical.gpg
    gpg_arm --no-default-keyring --keyring "$key" --no-sig-cache --with-colons \
        --list-options show-sig-expire,show-unusable-uids,show-unusable-subkeys --check-sigs >checks
    awk -F: -v f="$fpr" '$1=="sig"{n++; if($2!="!" || $13!=f || $11!="13x") exit 1}
        END{if(n!=3) exit 1}' checks
    # Successful self-signature checks alone do not prove the key is current.
    gpg_arm --no-default-keyring --keyring "$key" --no-sig-cache --with-colons \
        --faked-system-time 1924992000 --check-sigs >expired
    grep '^pub:e:' expired >/dev/null
    grep '^sig:!::1:EA74AB25721042C5:' expired >/dev/null
    asc=$verifier/drivedb.h.raw.asc
    db=$verifier/drivedb.h
    cp "$db" altered
    echo invalid >>altered
    gpg_arm --no-default-keyring --keyring "$key" --status-fd 1 --verify "$asc" "$db" >verified
    grep -F "[GNUPG:] VALIDSIG $fpr " verified
    if gpg_arm --no-default-keyring --keyring "$key" --status-fd 1 --verify "$asc" altered >rejected; then
        exit 1
    fi
    grep -F '[GNUPG:] BADSIG ' rejected >/dev/null
    test -z "$(ls -A home)"
    base=$PWD/combined
    arm gpgv --homedir "$PWD/home" --keyring "$key" --status-fd 1 "$asc" "$db" >verified-v
    grep -F "[GNUPG:] VALIDSIG $fpr " verified-v
    echo 'PASS arm926 GPG inspection, self-signature, database, modified bytes refused, gpgv'
}

case "$#:${1-}" in
    2:--prepare) prepare "$2" ;;
    4:--check) check "$2" "$3" "$4" ;;
    2:*) stage "$1" "$2" ;;
    *) exit 2 ;;
esac
