"""Additional S1 checks after the exact p1 handoff over a local USB guest."""


def verify(sh, first):
    # No transport in this test. Never start a listener or impersonate CESA.
    sh("test ! -e /run/revival-smb/s1-enabled && test ! -e /var/lib/revival-state/samba/s1-enabled")
    if not first:
        sh("test -f /var/lib/revival-state/samba/cesa-enabled")
        return
    sh("cd / && sha256sum -c /usr/share/revival/samba-s1/SHA256SUMS && "
       "sha256sum -c /usr/share/revival/samba-cesa/SHA256SUMS")
    sh("/usr/libexec/revival/samba-s1/smbd --version | grep -q '^Version 4.22.11'")
    for name in ("samba-s1", "samba-cesa", "stock"):
        exe = "/usr/sbin/smbd" if name == "stock" else f"/usr/libexec/revival/{name}/smbd"
        sh(f"/lib/ld-linux.so.3 --list {exe} >/run/map && ! grep -Eq 'not found|/home/|/tmp/' /run/map")
        contains = "" if name == "samba-s1" else "! "
        sh(f"{contains}grep -Fq /usr/lib/revival/samba-s1/tx.so /run/map")
        contains = "! " if name == "stock" else ""
        sh(f"{contains}grep -Fq /usr/lib/revival/samba-cesa/libgnutls.so.30 /run/map")
    sh("revival-smb-read-only s1-disable && ! revival-smb-read-only s1-enable")
    sh("mkdir -p /var/lib/revival-state/samba && : >/var/lib/revival-state/samba/cesa-enabled && "
       "revival-smb-read-only s1-enable && test -f /run/revival-smb/s1-enabled")
    sh("revival-smb-read-write s1-disable && test ! -e /run/revival-smb/s1-enabled && "
       "test -e /var/lib/revival-state/samba/cesa-enabled && revival-smb-read-only s1-enable")
