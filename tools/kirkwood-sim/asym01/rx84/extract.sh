#!/bin/sh
# From the private ETH-06 archive and temporary rebuild. No endpoint execution.
set -eu
cd "$1"
sha256sum -c - <<'PINS'
398afc24f73bb3846ce1d5de5e0242adbd61d78523002b4e034b7338d1f14c3e  endpoint.c
36869c0be50f543a473c0f1fc4af0222731c144bcace3d289d03aec3d5d36511  reused.h
9d766cd836c45604464c8a7422c3d5d823cc824c7e3d00efd30a2a71f9b0527b  strip
95d51f3cb52433540d7f57b95364da960e362932fe185681b296d7744c084b63  orig
PINS
sha256sum endpoint.c reused.h strip orig
echo 'endpoint.c'
nl -ba endpoint.c | sed -n '159,169p;196p;214,244p'
echo 'reused.h'
nl -ba reused.h | sed -n '58,68p' | sed 's/[[:space:]]*$//'
"${CC%gcc}nm" -n orig | grep -E ' (memcmp|__memcmpeq|expected|received)$'
"${CC%gcc}objdump" -d orig | sed -n '/^ *10c48:/,/^ *10c68:/p;/^ *29100:/,/^ *2916c:/p;/^ *29330:/,/^ *29340:/p;/^ *29378:/,/^ *29384:/p;/^ *29408:/,/^ *29414:/p;/^ *29450:/,/^ *29464:/p'
