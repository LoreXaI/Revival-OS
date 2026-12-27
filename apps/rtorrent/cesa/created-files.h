#pragma once

// Private session receipt v1. The broker supplies a 40-byte generation
// header. Only the daemon appends identities, at exclusive creation time.
// Missing birth time or an unavailable receipt always means "keep".
#include <cstdio>
#include <fcntl.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <unistd.h>
#include <torrent/object.h>
#include <torrent/object_stream.h>

namespace revival_files {
static std::string identity(int fd, const std::string& path, bool directory) {
    struct statx st{};
    const unsigned wanted = STATX_INO | STATX_BTIME | STATX_TYPE | STATX_UID | STATX_NLINK;
    if (fd < 0 || syscall(SYS_statx, fd, "", AT_EMPTY_PATH, wanted, &st) ||
        (st.stx_mask & wanted) != wanted || st.stx_uid != geteuid() ||
        (directory ? !S_ISDIR(st.stx_mode) : (!S_ISREG(st.stx_mode) || st.stx_nlink != 1)))
        return {};
    char prefix[80];
    const int size = std::snprintf(prefix, sizeof(prefix), "%c:%llu:%lld:%u:", directory ? 'd' : 'f',
                                   static_cast<unsigned long long>(st.stx_ino),
                                   static_cast<long long>(st.stx_btime.tv_sec), st.stx_btime.tv_nsec);
    if (size <= 0 || static_cast<size_t>(size) >= sizeof(prefix)) return {};
    torrent::Object item(std::string(prefix, size) + path);
    return torrent::object_sha1(&item);
}

static std::string receipt(const std::string& session, const std::string& hash) {
    return session + "/" + hash + ".revival-created";
}
}
