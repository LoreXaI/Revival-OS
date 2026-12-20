"""Emit a post-launch assertion for the existing *private* harness, no transport."""
import re

SMBD = "c1782d08c9a0ff5915cc8f9949c0b96e775d324c6c03f0eb0354ff45001bf564"
TLS = "6da01d2a6bac1c2646c1d00fa6007a8ea883f51b7c3cd4ddab22b42ce6b449e4"
NETTLE = "1daa3b8a7dc50a3f2ccb391d99de44c898f4b5eef7b65a4f7a20579868e180f8"


def assertion(remote, master, mode, provider, probe, dso_sha, worker=None):
    """Append to isolate.QUIET + isolate.guard(state). Verify worker if requested."""
    if (not re.fullmatch(r"/[A-Za-z0-9._/-]{1,113}", remote)
            or any(t in {"", ".", ".."} for t in remote[1:].split("/"))
            or not re.fullmatch(r"[a-f0-9]{64}", dso_sha)):
        raise ValueError("invalid private path or digest")
    if mode not in {"stock", "reuse"} or provider not in {"software", "afalg"} or probe not in {"clean","probe"}:
        raise ValueError("invalid arm")
    pids = [master] if worker is None else [master, worker]
    if len(set(pids)) != len(pids) or not all(type(p) is int and p > 1 for p in pids):
        raise ValueError("invalid pid")
    env = [f"LD_PRELOAD={remote}/p1.so", f"REVIVAL_SMB_P1={mode}"]
    if probe == "probe":
        env.append(f"REVIVAL_SMB_P1_LOG={remote}/samba/state/p1.csv")
    if provider == "afalg":
        env.append("REVIVAL_CCM_LAB=afalg")
        if probe == "probe":
            env.append("REVIVAL_CCM_TRACE=1")
    expected = "\n".join(sorted(env))
    return fr"""
set -eu
export LC_ALL=C
p1_dir={remote}
p1_exe=$p1_dir/samba/revival-lab-smb
p1_so=$p1_dir/p1.so
p1_tls=/usr/lib/revival/samba-cesa/libgnutls.so.30
p1_nettle=/usr/lib/libnettle.so.8.10
test -f "$p1_so"
test ! -L "$p1_so"
test -f "$p1_exe"
test ! -L "$p1_exe"
test "$(sha256sum "$p1_exe" | cut -d' ' -f1)" = {SMBD}
test "$(sha256sum "$p1_so" | cut -d' ' -f1)" = {dso_sha}
test "$(sha256sum "$p1_tls" | cut -d' ' -f1)" = {TLS}
test "$(sha256sum "$p1_nettle" | cut -d' ' -f1)" = {NETTLE}
p1_identity() {{
    test "$(readlink "$p1_proc/exe")" = "$p1_exe" || return 1
    awk -v master={master} -v proc="$p1_pid" '
        {{ sub(/^.*\) /,"")
           if (NF<20 || $3!=master || $4!=master || (proc!=master && $2!=master) || !$20) exit 1
           print $20 }}' "$p1_proc/stat"
}}
for p1_pid in {' '.join(map(str,pids))}; do
    p1_proc=/proc/$p1_pid
    p1_first=$(p1_identity)
    test -n "$p1_first"
    awk -v one="$p1_so" -v tls="$p1_tls" -v net="$p1_nettle" \
        -v ino="$(stat -c %i "$p1_so")" -v it="$(stat -c %i "$p1_tls")" \
        -v inett="$(stat -c %i "$p1_nettle")" '
        $2~/x/ {{
            if ($6==one && $5==ino && NF==6) p++
            if ($6==tls && $5==it && NF==6) t++
            if ($6==net && $5==inett && NF==6) n++
            if (($6~/\/libgnutls\.so/ && $6!=tls) || ($6~/\/libnettle\.so/ && $6!=net) ||
                $6~/\/(tx-buffers|aead-timing|b1-sites)\.so/) bad=1
        }}
        END {{exit bad || !p || !t || !n}}' "$p1_proc/maps"
    p1_env=$(tr '\000' '\n' < "$p1_proc/environ" |
        grep -E '^(LD_PRELOAD=|LD_LIBRARY_PATH=|LD_AUDIT=|REVIVAL_CCM_|REVIVAL_SMB_|K5_CCM_ARM=)' | sort)
    test "$p1_env" = '{expected}'
    p1_last=$(p1_identity)
    test "$p1_last" = "$p1_first"
done
echo p1-verified
"""
