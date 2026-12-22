/* SPDX-License-Identifier: GPL-3.0-or-later
 * Local descriptors for one supervisor. No global process, service state,
 * timeout policy or callbacks. Caller owns the descriptors it registers.
 */
#ifndef REVIVAL_WATCH_FDS_H
#define REVIVAL_WATCH_FDS_H
#include <stdbool.h>
#include <stdint.h>
#include <sys/epoll.h>
#include <sys/syscall.h>
#include <sys/timerfd.h>
#include <unistd.h>

struct watch_fds { int ep, timer, pidfd; };

static inline bool watch_add(const struct watch_fds *w, int fd, unsigned tag)
{
    struct epoll_event event = {.events = EPOLLIN, .data.u32 = tag};
    return fd >= 0 && !epoll_ctl(w->ep, EPOLL_CTL_ADD, fd, &event);
}

static inline void watch_close(struct watch_fds *w)
{
    if (w->ep >= 0) close(w->ep);
    if (w->timer >= 0) close(w->timer);
    if (w->pidfd >= 0) close(w->pidfd);
    *w = (struct watch_fds){-1,-1,-1};
}

static inline bool watch_open(struct watch_fds *w, unsigned timer_tag)
{
    *w = (struct watch_fds){epoll_create1(EPOLL_CLOEXEC), -1, -1};
    if (w->ep < 0) return false;
    w->timer = timerfd_create(CLOCK_MONOTONIC, TFD_CLOEXEC|TFD_NONBLOCK);
    if (watch_add(w, w->timer, timer_tag)) return true;
    watch_close(w);
    return false;
}

/* The ARM EABI sysroot used for H3 predates pidfd_open. The installed
 * kernel's ARM syscall table has entry 434. ENOSYS still falls back. */
#if !defined(SYS_pidfd_open) && defined(__linux__) && defined(__arm__) && defined(__ARM_EABI__) && defined(__NR_SYSCALL_BASE)
#define SYS_pidfd_open (__NR_SYSCALL_BASE + 434)
#endif

/* Optional. On failure retain the owner's periodic process checks. */
static inline bool watch_child(struct watch_fds *w, pid_t pid, unsigned tag)
{
#ifdef SYS_pidfd_open
    if (w->pidfd >= 0 || pid <= 1) return false;
    w->pidfd = syscall(SYS_pidfd_open, pid, 0);
    if (watch_add(w, w->pidfd, tag)) return true;
    if (w->pidfd >= 0) close(w->pidfd);
    w->pidfd = -1;
#else
    (void)w; (void)pid; (void)tag;
#endif
    return false;
}

static inline bool watch_arm(const struct watch_fds *w, unsigned ms)
{
    struct itimerspec ts = {.it_value = {ms / 1000, (ms % 1000) * 1000000L}};
    return ms && timerfd_settime(w->timer, 0, &ts, NULL) == 0;
}

static inline bool watch_expired(const struct watch_fds *w)
{
    uint64_t count;
    return read(w->timer, &count, sizeof(count)) == sizeof(count) && count == 1;
}
#endif
