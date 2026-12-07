#!/usr/bin/env python3
"""Exercise the Linux completion patch against disposable files on two mounts."""

from pathlib import Path
import errno
import os
import shutil
import stat
import subprocess
import sys
import tempfile


HARNESS = r"""
#include "RevivalCompletion.h"
#include <cassert>
#include <cstdarg>
#include <cstring>

static const char *fault;
static bool collisionInjected = false;

extern "C" long __real_syscall(long number, ...);
extern "C" long __wrap_syscall(long number, ...)
{
	assert(number == SYS_renameat2);
	va_list params;
	va_start(params, number);
	int sourceDir = va_arg(params, int);
	const char *source = va_arg(params, const char *);
	int targetDir = va_arg(params, int);
	const char *target = va_arg(params, const char *);
	int flags = va_arg(params, int);
	va_end(params);

	if (std::strcmp(fault, "no-rename") == 0) {
		errno = ENOSYS;
		return -1;
	}
	if (std::strcmp(fault, "rename-eio") == 0) {
		errno = EIO;
		return -1;
	}
	return __real_syscall(number, sourceDir, source, targetDir, target, flags);
}

extern "C" int __real_linkat(int sourceDir, const char *source, int targetDir, const char *target, int flags);
extern "C" int __wrap_linkat(int sourceDir, const char *source, int targetDir, const char *target, int flags)
{
	if (std::strcmp(fault, "late-collision") == 0 && !collisionInjected && (flags & AT_EMPTY_PATH)) {
		int writer = openat(targetDir, target, O_WRONLY | O_CREAT | O_EXCL, 0600);
		assert(writer >= 0);
		assert(write(writer, "other writer", 12) == 12);
		assert(close(writer) == 0);
		collisionInjected = true;
	}
	return __real_linkat(sourceDir, source, targetDir, target, flags);
}

extern "C" ssize_t __real_write(int fd, const void *buf, size_t count);
extern "C" ssize_t __wrap_write(int fd, const void *buf, size_t count)
{
	if (std::strcmp(fault, "no-space") == 0) {
		errno = ENOSPC;
		return -1;
	}
	if (std::strcmp(fault, "crash-copy") == 0 && count > 4096) {
		assert(__real_write(fd, buf, 4096) == 4096);
		_exit(71);
	}
	return __real_write(fd, buf, count);
}

extern "C" int __real_fsync(int fd);
extern "C" int __wrap_fsync(int fd)
{
	struct stat info {};
	assert(fstat(fd, &info) == 0);
	if (std::strcmp(fault, "dir-sync") == 0 && S_ISDIR(info.st_mode)) {
		errno = EIO;
		return -1;
	}
	return __real_fsync(fd);
}

int main(int argc, char **argv)
{
	assert(argc == 4);
	fault = argv[3];
	umask(077);
	RevivalCompletion::Download download(argv[1], "download.part", argv[2]);
	int result = download.Publish("complete");
	if (result == EEXIST) {
		result = download.Publish("complete(0)");
	}
	printf("%d %d\n", result, download.CleanupIncomplete());
}
"""


def exercise(harness, local, other):
    if local.stat().st_dev == other.stat().st_dev:
        raise RuntimeError("The test requires two filesystems")

    data = bytes(range(256)) * 1024

    def prepare(name, cross):
        src = local / (name + "-source")
        dst = (other if cross else local) / (name + "-target")
        src.mkdir()
        dst.mkdir()
        partial = src / "download.part"
        partial.write_bytes(data)
        partial.chmod(0o640)
        (src / "download.part.met").write_bytes(b"partial metadata")
        return src, dst, partial

    def run(src, dst, fault, result):
        output = subprocess.check_output([harness, src, dst, fault], text=True)
        assert tuple(map(int, output.split())) == result, (fault, output)
        assert {entry.name for entry in dst.iterdir()} <= {"complete", "complete(0)"}, fault

    src, dst, partial = prepare("in-place", False)
    inode = partial.stat().st_ino
    (dst / "complete").write_bytes(b"existing")
    run(src, dst, "normal", (0, 0))
    assert (dst / "complete").read_bytes() == b"existing"
    assert (dst / "complete(0)").read_bytes() == data
    assert (dst / "complete(0)").stat().st_ino == inode
    assert not partial.exists()

    src, dst, partial = prepare("dangling-symlink", False)
    link = dst / "complete"
    link.symlink_to("missing")
    run(src, dst, "normal", (0, 0))
    assert link.is_symlink() and os.readlink(link) == "missing"
    assert (dst / "complete(0)").read_bytes() == data

    src, dst, partial = prepare("link-compatibility", False)
    (dst / "complete").mkdir()
    run(src, dst, "no-rename", (0, 0))
    assert (dst / "complete").is_dir()
    assert (dst / "complete(0)").read_bytes() == data and not partial.exists()

    src, dst, partial = prepare("cross-link-compatibility", True)
    run(src, dst, "no-rename", (0, 0))
    assert (dst / "complete").read_bytes() == data and not partial.exists()

    src, dst, partial = prepare("cross-filesystem", True)
    run(src, dst, "late-collision", (0, 0))
    assert (dst / "complete").read_bytes() == b"other writer"
    finished = dst / "complete(0)"
    assert finished.read_bytes() == data and not partial.exists()
    assert stat.S_IMODE(finished.stat().st_mode) == 0o640

    src, dst, partial = prepare("copy-failure", True)
    (dst / "complete").write_bytes(b"existing")
    run(src, dst, "no-space", (errno.ENOSPC, 0))
    assert (dst / "complete").read_bytes() == b"existing"
    assert partial.read_bytes() == data
    assert (src / "download.part.met").read_bytes() == b"partial metadata"

    src, dst, partial = prepare("rename-failure", False)
    run(src, dst, "rename-eio", (errno.EIO, 0))
    assert partial.read_bytes() == data and not (dst / "complete").exists()

    src, dst, partial = prepare("commit-cleanup", True)
    run(src, dst, "dir-sync", (0, 1))
    assert partial.read_bytes() == data
    assert (dst / "complete").read_bytes() == data
    assert not (dst / "complete(0)").exists()

    src, dst, partial = prepare("copy-interrupted", True)
    result = subprocess.run([harness, src, dst, "crash-copy"], check=False)
    assert result.returncode == 71
    assert not (dst / "complete").exists() and partial.read_bytes() == data
    assert not list(dst.iterdir())

    if shutil.which("setfacl") and shutil.which("getfacl"):
        src, dst, partial = prepare("default-acl", True)
        partial.chmod(0o660)
        subprocess.run(["setfacl", "-m", "d:u:454:rw-,d:m::r--", dst], check=True)
        run(src, dst, "normal", (0, 0))
        permissions = subprocess.check_output(["getfacl", "-cpn", dst / "complete"], text=True)
        assert "user:454:rw-	#effective:r--" in permissions and "mask::r--" in permissions, permissions
        assert stat.S_IMODE((dst / "complete").stat().st_mode) == 0o640
        assert (dst / "complete").read_bytes() == data


def main():
    if len(sys.argv) != 2:
        raise SystemExit(f"Usage: {sys.argv[0]} PATCHED_AMULE_SOURCE")
    include = Path(sys.argv[1]).resolve() / "src"
    with tempfile.TemporaryDirectory(prefix="amule-completion-") as work, \
            tempfile.TemporaryDirectory(prefix="amule-completion-", dir="/dev/shm") as other:
        local = Path(work)
        source = local / "harness.cpp"
        source.write_text(HARNESS)
        harness = local / "harness"
        subprocess.run(["c++", "-D_GNU_SOURCE", "-D_FILE_OFFSET_BITS=64", "-std=c++17",
                        "-O2", "-Wall", "-Wextra", "-Werror", "-I", include, source,
                        "-Wl,--wrap=syscall,--wrap=write,--wrap=fsync,--wrap=linkat", "-o", harness], check=True)
        exercise(harness, local, Path(other))
    print("PASS no-replace completion, cross-mount copy, collision, recovery, mode and ACL")


if __name__ == "__main__":
    main()
