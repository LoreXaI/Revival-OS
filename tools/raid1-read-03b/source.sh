#!/bin/bash
set -euo pipefail
here=$(dirname "$(realpath -e "$0")")
ref=$(realpath -e "$1")
dest=$(realpath -e "$2")
cd "$dest"
test ! -e source
cp -as "$ref/src" source
cp "$ref/original.c" .
cp "$ref/src/include/linux/fs.h" original.h
echo '67f98e7975d80b6eb526b40e71ea26962e7e05278d9f2637dfb641dea7d52db5  original.h
415f9bad3f240660c62eb7add90a77862431bdda54dc3c4512a36c68f2bda147  original.c' | sha256sum -c -
unlink source/mm/readahead.c
unlink source/include/linux/fs.h
cp original.c source/mm/readahead.c
python3 -B -c "import runpy;print(runpy.run_path('$here/apply.py')['header'](open('original.h').read()),end='')" >source/include/linux/fs.h
