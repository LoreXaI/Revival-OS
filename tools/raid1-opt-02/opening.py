# SPDX-License-Identifier: GPL-2.0-or-later
"""Read-only lab transformation for a passive, isolated check sampler.

Input already includes OPT-01 diagnostic telemetry and clean_exchange.
The signed system and the publisher are never edited. No transport.
"""
from hashlib import sha256
from pathlib import Path
import re

NATIVE = Path(__file__).resolve().parents[2] / "buildroot/full-system/storage-protection/storage-protection.sh"
PINS = {NATIVE: "acdb211f65a36b410a2f2555e8574278dce95289273e2d1c18284ae42796aa91"}
SAMPLER_PIN = "bc911833324144f7e86206a3616e96742ecaaf24bfa1eb9c47d3e670dbc3d5ae"
POLICY = "one proven successor across passive check frame"
BASE = r"""
clean_exchange() {
    local old=$1 new=$2 rev stamp last
    set -- $old
    test "$#" = 14 && test "$1" = v1 && test "$5$6$7$8$9" = 00000 || return 1
    rev=$2 stamp=$4 last="${10} ${11} ${12} ${13} ${14}"
    set -- $new
    test "$#" = 14 && test "$1" = v1 && test "$5$6$7$8$9" = 00000 &&
        test "$2" -gt "$rev" && test "$4" -ge "$stamp" &&
        test "${10} ${11} ${12} ${13} ${14}" = "$last"
}
discarded=0
next_proof=
"""
REASONS = {120: "opening-guard-read-or-format", 121: "opening-stale-or-untrusted",
           122: "opening-active-protection", 123: "opening-replacement-without-clean-prior",
           124: "opening-successor-unverified", 125: "opening-scope-changed",
           117: "opening-pending-observed", 118: "opening-overflow-observed",
           119: "opening-intervening-activation", 126: "opening-acquisition-error"}
START = ('    storage_guard && test "$protect_fresh:$protect_p2p:$protect_index:'
         '$protect_maintenance:$protect_capacity:$protect_shutdown" = 1:0:0:0:0:0 || exit 52\n')
CHECKOUT = r'''    [ ! -L "$root/gate-proof" ] && [ ! -L "$root/gate" ] &&
        IFS= read -r second <"$root/gate-proof" && [ "$second" = "$proof" ] &&
        [ /proc/self/fd/4 -ef "$root/gate-proof" ] &&
        [ /proc/self/fd/3 -ef "$root/gate" ] || return 1
'''
TYPED_CHECKOUT = r'''    [ ! -L "$root/gate-proof" ] && [ ! -L "$root/gate" ] || return 1
    IFS= read -r second <"$root/gate-proof" || { opening_gate_state=acquire; return 1; }
    if [ "$second" != "$proof" ]; then
        # Both original descriptors already passed the native format,
        # metadata, inode and bit validation. Only a distinct proof read
        # from the path can mark this branch, before the next native read.
        storage_unsettled "$root" && return 1
        [ "$((uptime-stamp))" -le 330 ] &&
            [ "$proof" = "$opening_prior" ] || return 2
        opening_successor=$second
        return 2
    fi
    [ /proc/self/fd/4 -ef "$root/gate-proof" ] &&
        [ /proc/self/fd/3 -ef "$root/gate" ] || return 1
'''
ENTRY = r'''    opening_successor= revalidate_proof=
    opening_status=0
    opening_guard || opening_status=$?
    case "$opening_status" in
        0) ;;
        2)
            test "$opening_used" = 0 && test "$discarded" = 0 &&
                test -n "$opening_successor" && test -z "$next_proof" || exit 123
            opening_used=1
            opening_scope || exit 125
            admission_hold && exit 51
            revalidate_proof=$opening_successor
            opening_status=0
            opening_guard || opening_status=$?
            case "$opening_gate_state" in
                pending) exit 117;; overflow) exit 118;; stale) exit 121;; acquire) exit 126;;
            esac
            test "$opening_status" = 0 && test "$protect_fresh" = 1 &&
                test "$protect_token" = "$revalidate_proof" || exit 124
            opening_exchange "$opening_prior" "$protect_token" || exit "$?"
            discarded=52 ;;
        *) case "$opening_gate_state" in
               pending) exit 117;; overflow) exit 118;; stale) exit 121;;
               acquire) exit 126;; *) exit 120;;
           esac ;;
    esac
    if test "$protect_fresh" != 1; then
        case "$opening_gate_state" in pending) exit 117;; overflow) exit 118;; *) exit 121;; esac
    fi
    test "$protect_p2p:$protect_index:$protect_maintenance:$protect_capacity:$protect_shutdown" = 0:0:0:0:0 || exit 122
'''
SCOPE = r'''
opening_used=0
opening_prior=
opening_gate_state=
opening_unsettled() {
    if [ -e "$1/pending" ] || [ -L "$1/pending" ]; then
        opening_gate_state=pending
        return 0
    fi
    if [ -e "$1/overflow" ] || [ -L "$1/overflow" ]; then
        opening_gate_state=overflow
        return 0
    fi
    return 1
}
opening_exchange() {
    local old=$1 new=$2 rev stamp last
    set -- $old
    test "$#" = 14 && test "$1" = v1 || return 120
    test "$5$6$7$8$9" = 00000 || return 122
    rev=$2 stamp=$4 last="${10} ${11} ${12} ${13} ${14}"
    set -- $new
    test "$#" = 14 && test "$1" = v1 || return 120
    test "$5$6$7$8$9" = 00000 || return 122
    test "$2" -gt "$rev" && test "$4" -ge "$stamp" || return 124
    test "${10} ${11} ${12} ${13} ${14}" = "$last" || return 119
    clean_exchange "$old" "$new" || return 124
}
opening_scope() (
    bound && no_clients && test "$(read_attribute "$md/sync_action")" = "$target_action"
)
'''


def need(ok, what):
    if not ok:
        raise ValueError(what)


def pinned(path):
    raw = path.read_bytes()
    need(sha256(raw).hexdigest() == PINS[path], "exact dependency " + path.name)
    return raw


def once(text, old, new):
    need(text.count(old) == 1, "unique sampler anchor " + old[:65])
    return text.replace(old, new, 1)


def functions():
    native = pinned(next(iter(PINS))).decode("ascii")
    body = native[native.index("storage_bound_gate() {"):native.index("storage_guard_same() {")]
    body = once(body, CHECKOUT, TYPED_CHECKOUT)
    body = once(body, '    IFS= read -r proof <&4 && IFS= read -r gate <&3 || return 1',
                '    IFS= read -r proof <&4 && IFS= read -r gate <&3 || { opening_gate_state=acquire; return 1; }')
    body = once(body, "    meta=$(stat -Lc '%u:%g:%h:%a:%s:%i' /proc/self/fd/3 /proc/self/fd/4) || return 1",
                "    meta=$(stat -Lc '%u:%g:%h:%a:%s:%i' /proc/self/fd/3 /proc/self/fd/4) || { opening_gate_state=acquire; return 1; }")
    body = once(body, "storage_bound_gate() {", "opening_bound_gate() {")
    body = once(body, "storage_guard() {", "opening_guard() {")
    need(body.count('storage_unsettled "$root"') == 3, "native opening marker checks")
    body = body.replace('storage_unsettled "$root"', 'opening_unsettled "$root"')
    body = once(body, '    protect_fresh=0 protect_token=', '    protect_fresh=0 protect_token= opening_gate_state=')
    body = once(body, '    if [ "$((uptime-stamp))" -gt 330 ]; then',
                '    if [ "$((uptime-stamp))" -gt 330 ]; then\n        opening_gate_state=stale')
    body = once(body, '    storage_bound_gate "$root"', '    opening_bound_gate "$root"')
    return body


def edit(raw):
    """Apply after diagnostic telemetry and passive.py edits; sole use is solo."""
    for path in PINS:
        pinned(path)
    text = raw.decode("ascii")
    need(re.search(r'^target_action=(?:idle|check)$', text, re.M) is not None, "native solo action")
    need(text.count("\nclean_exchange() {") == 1 and text.count("\n    discarded=0\n") == 1
         and text.count("\nbound() {") == 1 and text.count("\nno_clients() {") == 1,
         "same scoped solo sampler with passive verification")
    need(not any(int(rc) in REASONS for rc in re.findall(r'\bexit ([0-9]+)\b', text)), "distinct exit codes")
    text = once(text, "\nwhile :; do\n    admission_hold", SCOPE + "\n" + functions() + "while :; do\n    admission_hold")
    text = once(text, START, ENTRY)
    # The paid boundary read already yields a canonical fresh proof when
    # its token differs. Refine only reasons that comparison can prove.
    text = once(text, '    test "$protect_token" = "$1" || return "$(($2 + 14))"\n',
                '    if test "$protect_token" != "$1"; then\n'
                '        local compare_rc=0\n'
                '        opening_exchange "$1" "$protect_token" || compare_rc=$?\n'
                '        case "$compare_rc" in 119|122) exit "$compare_rc";; esac\n'
                '        return "$(($2 + 14))"\n'
                '    fi\n')
    for code in (74, 114):
        condition = f'        test "$reason" -eq {code} && test "$discarded" = 0 &&\n'
        text = once(text, condition, condition.rstrip("\n") + ' test "$opening_used" = 0 &&\n')
    need(text.count('        discarded=$reason\n') == 2, "two existing passive recovery branches")
    text = text.replace('        discarded=$reason\n', '        discarded=$reason\n        opening_used=1\n')
    text = once(text, '    sample_gate_same "$token" 100 || {\n',
                '    if test "$discarded" = 52; then opening_scope || exit 125; fi\n'
                '    sample_gate_same "$token" 100 || {\n')
    # The render already verifies the closing token, thermal frame and clients
    # before emitting and incrementing. Preserve its exact last accepted proof
    # in the same shell, with no transfer or journal.
    text = once(text, "    discarded=0\n    i=$((i + 1))", "    opening_prior=$token\n    discarded=0\n    i=$((i + 1))")
    return text.encode("ascii")
