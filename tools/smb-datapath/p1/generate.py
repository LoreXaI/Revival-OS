"""Build only. Generate private child environments from the pinned r4 supervisor."""
import argparse
import hashlib
from pathlib import Path
import subprocess

BASE = Path(__file__).resolve().parents[3] / "docs/evidence/v1.91-rc1/tools/smb-datapath/tx-buffers/serve-tx.c"
DIGEST = "51f35cecca183eb68b6063857c0d52ab8668974f58598fde06d652e547c8ca4e"


def source(mode, provider, probe):
    if mode not in {"stock", "reuse"} or provider not in {"software", "afalg"} or probe not in {"clean", "probe"}:
        raise ValueError("unknown P1 launcher")
    raw = BASE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != DIGEST:
        raise ValueError("supervisor changed")
    text = raw.decode("ascii")
    start = text.index('        unsetenv("LD_LIBRARY_PATH")')
    end = text.index('        execl(exe,', start)
    # Keep supervision, reaping and the launch API of the pinned laboratory.
    child = r"""
        char conf[160], exe[160], logs[160], library[160];
        size_t n = strlen(argv[1]);
        if (n <= 6 || n > 120 || argv[1][0] != '/' || strcmp(argv[1]+n-6, "/samba") ||
            strpbrk(argv[1], ": \t\r\n") || strstr(argv[1], "/../")) _exit(3);
        snprintf(conf,sizeof(conf),"%s/smb.conf",argv[1]);
        snprintf(exe,sizeof(exe),"%s/revival-lab-smb",argv[1]);
        snprintf(logs,sizeof(logs),"%s/state",argv[1]);
        snprintf(library,sizeof(library),"%.*s/p1.so",(int)n-6,argv[1]);
        const char *names[] = {"LD_LIBRARY_PATH","LD_PRELOAD","LD_AUDIT","REVIVAL_CCM_TRACE",
            "REVIVAL_CCM_LAB","REVIVAL_SMB_TX_LOG","REVIVAL_SMB_AEAD_TIMINGS",
            "REVIVAL_SMB_TX","REVIVAL_SMB_P1_LOG","REVIVAL_SMB_P1","K5_CCM_ARM",NULL};
        for (const char **p = names; *p; ++p)
            if (unsetenv(*p)) _exit(3);
"""
    child += f'        if (setenv("LD_PRELOAD",library,1) || setenv("REVIVAL_SMB_P1","{mode}",1)) _exit(3);\n'
    if provider == "afalg":
        child += '        if (setenv("REVIVAL_CCM_LAB","afalg",1)) _exit(3);\n'
        if probe == "probe":
            child += '        if (setenv("REVIVAL_CCM_TRACE","1",1)) _exit(3);\n'
    if probe == "probe":
        child += r"""
        char path[160];
        snprintf(path,sizeof(path),"%s/state/p1.csv",argv[1]);
        int trace=open(path,O_WRONLY|O_CREAT|O_EXCL|O_CLOEXEC|O_NOFOLLOW,0600);
        if (trace<0 || close(trace) || setenv("REVIVAL_SMB_P1_LOG",path,1)) _exit(3);
"""
    return text[:start] + child + text[end:]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cc", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(mode=0o700)
    for mode in ("stock", "reuse"):
        for provider in ("software", "afalg"):
            for probe in ("clean", "probe"):
                name = f"serve-p1-{mode}-{provider}-{probe}"
                c = args.out / (name+".c")
                c.write_text(source(mode, provider, probe))
                out = args.out / name
                subprocess.run([args.cc, "-std=gnu11", "-Wall", "-Wextra", "-Werror",
                                "-fstack-protector-strong", "-D_FORTIFY_SOURCE=2", "-O2",
                                "-Wl,-z,now,-z,relro", str(c), "-o", str(out)], check=True)
                print(hashlib.sha256(out.read_bytes()).hexdigest(), name)
