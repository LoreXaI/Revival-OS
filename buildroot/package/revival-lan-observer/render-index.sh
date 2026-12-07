#!/bin/sh
# Render the authenticated observer page for the installed capabilities.
set -eu
case "$#:${1:-}:${2:-}" in
    2:0:0|2:0:1|2:1:0|2:1:1) ;;
    *) printf '%s\n' 'Usage: render-index.sh PACKAGE_MANAGER MEDIA_RUNTIME (0 or 1)' >&2; exit 2 ;;
esac

here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
ui=$here/../../../ui/phase4
packages=no
media=no
[ "$1" = 0 ] || packages=yes
[ "$2" = 0 ] || media=yes

sed -e "/<!-- files-view -->/r $ui/files.html" \
    -e "/<!-- share-permissions-view -->/r $ui/share-permissions.html" \
    -e 's/<!-- Template sorgente Revival\..* -->/<!-- Pagina generata da render-index.sh -->/' \
    -e 's/Sola lettura · Loopback/Sola lettura · LAN autenticata/' \
    -e "s/data-package-manager=\"no\"/data-package-manager=\"$packages\"/" \
    -e "s/data-media-runtime=\"no\"/data-media-runtime=\"$media\"/" \
    "$ui/observer.html"
