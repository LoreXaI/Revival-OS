#ifndef REVIVAL_APP_IDENTITY_H
#define REVIVAL_APP_IDENTITY_H

/* Payloads inherit neither the launcher's groups nor its file handles.
 * Only system service identities (below the first managed account) may run.
 * All paths bound inside the jail are supplied by the trusted system launcher.
 * Standard streams must be service I/O, never borrowed data files. */
#include <errno.h>
#include <grp.h>
#include <linux/capability.h>
#include <stdbool.h>
#include <sys/prctl.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <unistd.h>

#if !defined(SYS_close_range) && defined(__arm__)
#define SYS_close_range (__NR_SYSCALL_BASE + 436)
#endif

static inline int app_enter_service(const char *jail, uid_t uid, gid_t gid, const char *service_lock)
{
    if (!uid || uid == 457 || uid >= 2000 || !gid || gid == 457 || gid >= 2000 || !jail || *jail != '/') {
        errno = EINVAL;
        return -1;
    }
    if (service_lock) {
        struct stat kept, expected;
        if (fstat(8, &kept) || lstat(service_lock, &expected) ||
            !S_ISREG(kept.st_mode) || kept.st_uid || kept.st_nlink != 1 ||
            kept.st_dev != expected.st_dev || kept.st_ino != expected.st_ino) {
            errno = EPERM;
            return -1;
        }
        if (syscall(SYS_close_range, 3U, 7U, 0U) || syscall(SYS_close_range, 9U, ~0U, 0U))
            return -1;
    } else if (syscall(SYS_close_range, 3U, ~0U, 0U)) {
        return -1;
    }
    if (chroot(jail) || chdir("/") || setgroups(0, NULL) ||
        setresgid(gid, gid, gid) || setresuid(uid, uid, uid) ||
        prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0))
        return -1;
    struct __user_cap_header_struct h = { .version = _LINUX_CAPABILITY_VERSION_3 };
    struct __user_cap_data_struct caps[_LINUX_CAPABILITY_U32S_3] = {0};
    if (syscall(SYS_capget, &h, caps)) return -1;
    for (size_t i = 0; i < _LINUX_CAPABILITY_U32S_3; ++i) {
        if (caps[i].effective || caps[i].permitted || caps[i].inheritable) {
            errno = EPERM;
            return -1;
        }
    }
    return 0;
}
#endif
