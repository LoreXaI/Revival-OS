"""Synthetic file trees only. No live processes or transport."""
from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import guard
import generate


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def verify(remote):
    stub = remote/"samba/revival-lab-smb"
    stub.parent.mkdir()
    dso = remote/"p1.so"
    tls = remote/"libgnutls.so.30"
    net = remote/"libnettle.so.8.10"
    for path in (stub,dso,tls,net):
        path.write_text(path.name)
    guard.SMBD, guard.TLS, guard.NETTLE = map(digest, (stub,tls,net))
    for pid in (111,222):
        proc = remote/str(pid)
        proc.mkdir()
        (proc/"exe").symlink_to(stub)
        (proc/"stat").write_text(f"{pid} (smb d) S 111 111 111" + " 0"*15 + " 99\n")
        (proc/"maps").write_text("".join(
            f"0-1 r-xp 00 01:01 {path.stat().st_ino} {path}\n" for path in (dso,tls,net)))

    def check(mode, provider, probe, ok):
        script = guard.assertion(str(remote),111,mode,provider,probe,digest(dso),222)
        script = (script.replace("/proc/$p1_pid", f"{remote}/$p1_pid")
                  .replace("/usr/lib/revival/samba-cesa/libgnutls.so.30", str(tls))
                  .replace("/usr/lib/libnettle.so.8.10",str(net)))
        assert "/proc/" not in script
        result = subprocess.run(["sh","-c",script], capture_output=True)
        assert not result.stderr and ((result.returncode == 0) == ok)
        assert result.stdout == (b"p1-verified\n" if ok else b"")

    for mode in ("stock","reuse"):
        for provider in ("afalg","software"):
            for probe in ("clean","probe"):
                src = generate.source(mode,provider,probe)
                assert f'setenv("REVIVAL_SMB_P1","{mode}"' in src
                assert ('setenv("REVIVAL_CCM_LAB","afalg"' in src) == (provider == "afalg")
                assert ('setenv("REVIVAL_CCM_TRACE","1"' in src) == (provider == "afalg" and probe == "probe")
                assert ('setenv("REVIVAL_SMB_P1_LOG",path' in src) == (probe == "probe")
                env = [f"LD_PRELOAD={dso}",f"REVIVAL_SMB_P1={mode}"]
                if probe == "probe":
                    env.append(f"REVIVAL_SMB_P1_LOG={stub.parent}/state/p1.csv")
                if provider == "afalg":
                    env.append("REVIVAL_CCM_LAB=afalg")
                    if probe == "probe":
                        env.append("REVIVAL_CCM_TRACE=1")
                for pid in (111,222):
                    (remote/str(pid)/"environ").write_bytes(("\0".join(env)+"\0").encode())
                check(mode,provider,probe,True)
                with (remote/"222/environ").open("ab") as f:
                    f.write(b"REVIVAL_SMB_TX=stream32\0")
                check(mode,provider,probe,False)


with TemporaryDirectory(dir="/tmp") as work:
    verify(Path(work))
print("8 launcher profiles and synthetic proc guards OK")
