#!/bin/bash
set -euo pipefail
here=$(dirname "$(realpath -e "$0")")
bash "$here/stage.sh" "$1"
bash "$here/../build.sh" "$N/$1" "$1"
