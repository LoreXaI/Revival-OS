#!/bin/sh
# Lab cross-architecture fixture, never run in the target OS. Public sources only.
set -eu
[ "$#" = 1 ] || exit 2
umask 077
mkdir "$1"
cd "$1"
export GNUPGHOME=$PWD
get() { curl -q --proto '=https' --max-time 30 --fail --silent --show-error "$1" -o "$2"; }
get https://raw.githubusercontent.com/smartmontools/smartmontools/main/src/update-smart-drivedb.in official.in
awk '/^-----BEGIN PGP PUBLIC KEY BLOCK-----/{p=1}p{print}/^-----END PGP PUBLIC KEY BLOCK-----/{exit}' official.in > key.asc
gpg --batch --dearmor <key.asc >smartmontools.gpg
gpg --batch --with-colons --show-keys key.asc >info
awk -F: '$1=="pub"{n++;t=$7} $1=="fpr"{p=$10}
    END{if(n!=1 || p!="DEC7AE47968B7C875947F2A9EA74AB25721042C5" || t!=1924991999) exit 1;print t}' info >smartmontools.gpg.expires
echo '1fe5f33a2b3a0808bfb7d78ad8f71c6b7fe8fe59d20bee5164077384efc407e0  smartmontools.gpg' | sha256sum -c -
get https://raw.githubusercontent.com/smartmontools/smartmontools/refs/heads/drivedb/7.3/smartmontools/drivedb.h drivedb.h
get https://raw.githubusercontent.com/smartmontools/smartmontools/refs/heads/drivedb/7.3/smartmontools/drivedb.h.raw.asc drivedb.h.raw.asc
gpgv --keyring "$PWD/smartmontools.gpg" drivedb.h.raw.asc drivedb.h
# SHA256 from Debian 13 trixie armel binary index (d5de45b7), November 2026.
while read -r sha name; do
    file=${name##*/}
    get "https://deb.debian.org/debian/$name" "$file"
    echo "$sha  $file" | sha256sum -c -
    dpkg-deb -x "$file" deps
done <<'PACKAGES'
5a8c91484148475b8e794bc8eef5cf26362829193b7f38ce9939ac156c8f6087 pool/main/b/bzip2/libbz2-1.0_1.0.8-6_armel.deb
913dd5ead4894e16fcb34146cce02370aeda957f4a5c597cc22d46e723786c9f pool/main/g/gnupg2/gpgv_2.4.7-21+deb13u1+b5_armel.deb
7c2c25dfe1163c393f48a241d759f3df6359050707815e84759ae9926ae93cd0 pool/main/libg/libgcrypt20/libgcrypt20_1.11.0-7+deb13u1_armel.deb
f0580e87d963d09d57d06476a2f30f6e3edec8688ed9fe576c194f5ac64adf14 pool/main/libg/libgpg-error/libgpg-error0_1.51-4_armel.deb
PACKAGES
