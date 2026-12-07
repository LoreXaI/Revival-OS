#!/bin/sh
set -eu

if [ "$#" -ne 2 ]; then
    echo "Uso: $0 SORGENTI-AMULE-3.2.0 DIRECTORY-ASSET-NUOVA" >&2
    exit 2
fi
project=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
source_tree=$(CDPATH= cd -- "$1" && pwd)
output=$2
revision=0db738ed62ae660de2970db494976ca592bd878b
if [ -e "$output" ] || [ -L "$output" ]; then
    echo "La directory di destinazione deve essere nuova." >&2
    exit 2
fi
if [ -e "$source_tree/.git" ] && [ "$(git -C "$source_tree" rev-parse HEAD)" != "$revision" ]; then
    echo "I sorgenti non corrispondono ad aMule 3.2.0." >&2
    exit 2
fi

scratch=$(mktemp -d)
cleanup() {
    rm -r -- "$scratch"
}
trap cleanup EXIT
mkdir -p "$scratch/src/webapi"
cp -R -- "$source_tree/src/webapi/static" "$scratch/src/webapi/static"
patch --batch --forward --fuzz=0 --directory="$scratch" -p1 < "$project/upstream-3.2.0.patch"
tree=$scratch/src/webapi/static
install -m 0644 "$project/revival-boot.js" "$tree/js/boot.js"
install -m 0644 "$project/revival-app.js" "$tree/js/app.js"
install -m 0644 "$project/revival-events.js" "$tree/js/events.js"
install -m 0644 "$project/revival-pages.js" "$tree/js/revival-pages.js"
install -m 0644 "$project/revival.css" "$tree/css/revival.css"
mkdir -p -- "$(dirname -- "$output")"
cp -R -- "$tree" "$output"
