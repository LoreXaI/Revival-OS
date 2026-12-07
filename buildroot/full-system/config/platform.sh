# Shared functions for the trusted configuration adapters.
export PATH=/usr/sbin:/usr/bin:/sbin:/bin LC_ALL=C
umask 077

state=/var/lib/revival-state

config_fail() { printf 'Revival %s: %s\n' "$domain" "$1" >&2; exit 1; }
config_invalid() { printf 'Revival %s: %s\n' "$domain" "$1" >&2; exit 2; }

require_state() {
    /usr/sbin/revival-state require >/dev/null || config_fail 'Verified state is unavailable.'
}

policy_present() {
    [ -e "$1" ] || [ -L "$1" ]
}

protect_policy() {
    [ -f "$1" ] && [ ! -L "$1" ] &&
        ls -ldn -- "$1" | awk -v max="$2" '
            $1=="-rw-------" && $2==1 && $3==0 && $4==0 && $5>0 && $5<=max {ok=1}
            END {exit !ok}
        '
}

single_policy_line() {
    local value
    protect_policy "$1" "$2" && IFS= read -r value < "$1" &&
        printf '%s\n' "$value" | cmp -s - "$1" || config_fail "Invalid ${1##*/} policy."
    printf '%s\n' "$value"
}

config_records() {
    # First return known fields in a fixed order, then let each adapter
    # validate their types and native semantics.
    awk -F '\t' -v fields="$*" '
        BEGIN {n=split(fields, keys, " "); for (i=1; i<=n; i++) allowed[keys[i]]=1}
        NF!=2 || !($1 in allowed) || $1 in records || $2=="" || $2~/[[:cntrl:]]/ {invalid=1; exit}
        {records[$1]=$2}
        END {
            if (invalid || NR!=n) exit 1
            for (i=1; i<=n; i++) print records[keys[i]]
        }
    '
}

expect_native() {
    local expected=${REVIVAL_CONFIG_EXPECTED_NATIVE:-} actual
    [ -n "$expected" ] || return 0
    actual=$(sha256sum) || config_fail 'Could not fingerprint the native configuration.'
    [ "${actual%% *}" = "$expected" ] || config_fail 'The native configuration changed while applying settings.'
}

stage_policy() {
    staging=$(mktemp -- "$state/.${domain}-settings.XXXXXX") || config_fail 'Could not stage policy.'
    trap 'rm -f -- "$staging"' EXIT
    trap 'exit 1' HUP INT TERM
}

commit_policy() {
    mv -fT -- "$staging" "$1"
}
