listener_positive_u64() {
    case "$1" in ''|0*|*[!0-9]*) return 1 ;; esac
    test "${#1}" -le 19 || { test "${#1}" -eq 20 && test "$1" '<' 18446744073709551616; }
}

listener_start() {
    test -f "$1" && test ! -L "$1" || return 1
    {
        IFS= read -r stat_line || return 1
        stat_extra=
        if IFS= read -r stat_extra || test -n "$stat_extra"; then return 1; fi
    } < "$1" || return 1
    test "${#stat_line}" -le 4094 || return 1
    case "$stat_line" in "$2 ("*') '*) ;; *) return 1 ;; esac
    stat_fields=${stat_line##*)}
    case "$stat_fields" in ' '*) stat_fields=${stat_fields# } ;; *) return 1 ;; esac
    stat_left=19
    while test "$stat_left" -gt 0; do
        case "$stat_fields" in ' '*) return 1 ;; *' '*) stat_fields=${stat_fields#* } ;; *) return 1 ;; esac
        stat_left=$((stat_left - 1))
    done
    case "$stat_fields" in *' '*) attested_start=${stat_fields%% *} ;; *) return 1 ;; esac
    listener_positive_u64 "$attested_start"
}

listener_link() {
    # Preserve a trailing newline in the link value across command substitution.
    readlink -n "$1" || return 1
    printf '.'
}

listener_confirm() {
    current_id=$(stat -Lc '%d:%i' /proc/self/fd/8) || exit 1
    test "$current_id" = "$2" || exit 1
    listener_start /proc/self/fd/8/stat "$1" || exit 1
    test "$attested_start" = "$3" || exit 1
}

listener_held() {
    held=/proc/self/fd/9
    lp=$1
    listen_addr=$2
    expected_exe=$3
    held_id=$(stat -Lc '%d:%i' "$held") || exit 1
    listener_start "$held/stat" "$lp" || exit 1
    initial_start=$attested_start
    inode=$(awk -v addr="$listen_addr" '$2==addr && $4=="0A" {n++; print $10} END {exit n!=1}' /proc/net/tcp) || exit 1
    listener_positive_u64 "$inode" || exit 1

    test -d "$held/fd" && test ! -L "$held/fd" || exit 1
    for entry in "$held"/fd/.[!.]* "$held"/fd/..?*; do
        if test -e "$entry" || test -L "$entry"; then exit 1; fi
    done
    set -- "$held"/fd/*
    test "$#" -le 1024 || exit 1
    for fd in "$@"; do
        fd_name=${fd##*/}
        case "$fd_name" in ''|*[!0-9]*|0[0-9]*) exit 1 ;; esac
        test "${#fd_name}" -le 10 && test "$fd_name" -le 2147483647 || exit 1
    done

    exe=$(listener_link "$held/exe") || exit 1
    test "$exe" = "$expected_exe." || exit 1
    found=no
    expected_link="socket:[$inode]."
    for fd in "$@"; do
        link=$(listener_link "$fd") || exit 1
        if test "$link" = "$expected_link"; then
            confirmed=$(listener_link "$fd") || exit 1
            test "$confirmed" = "$expected_link" || exit 1
            found=yes
            break
        fi
    done
    test "$found" = yes || exit 1
    master=/proc/$lp
    test -d "$master" && test ! -L "$master" || exit 1
    listener_confirm "$lp" "$held_id" "$initial_start" 8< "$master" || exit 1
    printf '%s:%s:%s\n' "$lp" "$initial_start" "$inode"
}

listener() {
    export LC_ALL=C
    set +f
    lp=$1
    listener_positive_u64 "$lp" || exit 1
    test "${#lp}" -le 7 && test "$lp" -ge 2 && test "$lp" -le 4194304 || exit 1
    master=/proc/$lp
    test -d "$master" && test ! -L "$master" || exit 1
    listener_held "$lp" "$2" "$3" 9< "$master" || exit 1
}
