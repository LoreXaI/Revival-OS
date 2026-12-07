#!/usr/bin/env python3
"""Exercise the patched allocation task with deterministic filesystem failures."""

import argparse
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


FIXTURE = r"""
#include <algorithm>
#include <cassert>
#include <cerrno>
#include <cstddef>
#include <cstdint>
#include <memory>
#include <new>
#include <sys/types.h>

using uint8 = std::uint8_t;
using uint64 = std::uint64_t;
using int64_t = std::int64_t;
constexpr int64_t wxInvalidOffset = -1;
constexpr auto MiB = 1024 * 1024;

static struct {
    uint64 size = MiB + 17;
    uint64 reserve = 128 * MiB;
    int64_t available = 256 * MiB;
    uint64 existing = 0;
    int allocation_error = 0;
    int write_error = 0;
    int close_error = 0;
    bool open_failed = false;
    bool short_write = false;
} scenario;

static unsigned int native_calls;
static unsigned int open_calls;
static uint64 bytes_written;

[[maybe_unused]] static int libc_allocate()
{
    ++native_calls;
    errno = scenario.allocation_error;
    return errno ? -1 : 0;
}

[[maybe_unused]] static int posix_allocate()
{
    ++native_calls;
    errno = 0;
    return scenario.allocation_error;
}

#define fallocate(...) libc_allocate()
#define syscall(...) libc_allocate()
#define posix_fallocate(...) posix_allocate()

struct CPath {
    CPath RemoveExt() const { return {}; }
    static int64_t GetFreeSpaceAt(CPath) { return scenario.available; }
};

struct thePrefs {
    static bool IsCheckDiskspaceEnabled() { return true; }
    static uint64 GetMinFreeDiskSpace() { return scenario.reserve; }
    static CPath GetTempDir() { return {}; }
};

template <typename T> using CScopedArray = std::unique_ptr<T[]>;

struct CSafeIOException {};

class CFile {
    bool opened = false;

public:
    enum { read_write };

    bool Open(CPath, int)
    {
        ++open_calls;
        opened = !scenario.open_failed;
        return opened;
    }

    bool IsOpened() const { return opened; }
    bool IsEmpty() const { return scenario.existing == 0; }

    bool Close()
    {
        assert(opened);
        opened = false;
        errno = scenario.close_error;
        return !errno;
    }

    void Write(const void *buffer, std::size_t count)
    {
        assert(opened && count <= MiB && *static_cast<const uint8*>(buffer) == 0);
        if (scenario.write_error || scenario.short_write) {
            errno = scenario.write_error;
            throw CSafeIOException();
        }
        bytes_written += count;
    }
};

enum : uint8 {
    PS_READY, PS_ERROR, PS_PAUSED, PS_INSUFFICIENT, PS_WAITING_FOR_HASH,
    PS_HASHING, PS_ALLOCATING, PS_COMPLETING, PS_COMPLETE
};

struct CPartFile {
    uint8 status = PS_READY;
    bool m_paused = false;
    bool m_insufficient = false;

    uint64 GetFileSize() const { return scenario.size; }
    CPath GetFullName() const { return {}; }
    uint8 GetStatus(bool ignorepause = false) const;
};

struct CAllocateFileTask {
    CPartFile file;
    CPartFile *m_file = &file;
    long m_result = ENOSYS;
    void Entry();
};
"""

CASES = r"""
static void expect(int error, bool opened, bool allocated, uint64 zeroes = 0)
{
    CAllocateFileTask task;
    native_calls = open_calls = bytes_written = 0;
    task.Entry();
    assert(task.m_result == error);
    assert(open_calls == static_cast<unsigned>(opened));
    assert(native_calls == static_cast<unsigned>(allocated));
    assert(bytes_written == zeroes);
}

int main()
{
    scenario = {};
    scenario.size = 0;
    expect(0, false, false);

    scenario = {};
    scenario.size = UINT64_MAX;
    expect(ENOSPC, false, false);

    scenario = {};
    scenario.open_failed = true;
    expect(EIO, true, false);

#if defined(HAVE_FALLOCATE) || defined(HAVE_SYS_FALLOCATE) || defined(HAVE_POSIX_FALLOCATE)
    constexpr bool has_native = true;
    scenario = {};
    expect(0, true, true);

    for (int error : { ENOSPC, EDQUOT, EIO, EROFS, EFBIG, EINVAL, EINTR, EPERM, EBADF }) {
        scenario.allocation_error = error;
        expect(error, true, true);
    }
    scenario.close_error = EIO;
    scenario.allocation_error = ENOSPC;
    expect(ENOSPC, true, true);
    scenario.allocation_error = 0;
    expect(EIO, true, true);
#else
    constexpr bool has_native = false;
#endif

    for (int error : { ENOSYS, EOPNOTSUPP, ENOTSUP }) {
        scenario = {};
        scenario.allocation_error = error;
        scenario.available = wxInvalidOffset;
        expect(0, true, has_native, scenario.size);

        scenario.existing = 1;
        expect(has_native ? error : ENOSYS, true, has_native);
        scenario.existing = scenario.size;
        expect(has_native ? error : ENOSYS, true, has_native);
    }

    scenario = {};
    scenario.allocation_error = EOPNOTSUPP;
    scenario.write_error = ENOSPC;
    expect(ENOSPC, true, has_native);

    scenario.write_error = 0;
    scenario.short_write = true;
    expect(EIO, true, has_native);

    scenario.short_write = false;
    scenario.close_error = EDQUOT;
    expect(EDQUOT, true, has_native, scenario.size);

    CPartFile download;
    assert(CanCancelDownload(download.GetStatus()));
    download.status = PS_ALLOCATING;
    assert(!CanCancelDownload(download.GetStatus()));
    download.m_paused = true;
    assert(download.GetStatus() == PS_ALLOCATING);
    assert(!CanCancelDownload(download.GetStatus()));
    download.m_insufficient = true;
    assert(!CanCancelDownload(download.GetStatus()));
    download.status = PS_READY;
    assert(download.GetStatus() == PS_INSUFFICIENT);
    assert(CanCancelDownload(download.GetStatus()));
}
"""


def extract(source, start, end):
    text = source.read_text()
    offset = text.index(start)
    return text[offset:text.index(end, offset)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="aMule source with the Revival patches applied")
    parser.add_argument("--cxx", default="c++")
    args = parser.parse_args()
    src = args.source / "src"
    code = FIXTURE + extract(src / "ThreadTasks.cpp", "void CAllocateFileTask::Entry()",
                             "void CAllocateFileTask::OnExit()")
    code += extract(src / "DownloadCommand.h", "inline bool CanCancelDownload(", "// Resolve at execution")
    code += extract(src / "PartFile.cpp", "uint8 CPartFile::GetStatus(bool", "void CPartFile::AddDeadSource(")
    code += CASES
    with TemporaryDirectory(prefix="amule-preallocation-") as directory:
        path = Path(directory)
        fixture = path / "test.cpp"
        fixture.write_text(code)
        for feature in ("HAVE_FALLOCATE", "HAVE_SYS_FALLOCATE", "HAVE_POSIX_FALLOCATE", None):
            flags = [f"-D{feature}"] if feature else []
            executable = path / "test"
            subprocess.run([args.cxx, "-std=c++17", "-Wall", "-Wextra", "-Werror",
                            *flags, fixture, "-o", executable], check=True)
            subprocess.run([executable], cwd=path, check=True)
            print(f"PASS {feature or 'no native allocation'}")


if __name__ == "__main__":
    main()
