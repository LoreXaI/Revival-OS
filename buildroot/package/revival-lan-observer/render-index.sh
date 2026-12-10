#!/bin/sh
# Render the authenticated observer shell or stage its complete static assets.
set -eu
case "$#:${1:-}:${2:-}" in
    [23]:0:0|[23]:0:1|[23]:1:0|[23]:1:1) ;;
    *) printf '%s\n' 'Usage: render-index.sh PACKAGE_MANAGER MEDIA_RUNTIME [PUBLIC_DIRECTORY]' >&2; exit 2 ;;
esac

here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
exec python3 "$here/../../../ui/phase4/dashboard_assets.py" "$@"
