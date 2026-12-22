/* SPDX-License-Identifier: GPL-3.0-or-later
 * Early web checks only. Notification loss never postpones reconciliation. */
#ifndef WEB_WATCH_EVENTS_H
#define WEB_WATCH_EVENTS_H
#include "watch-fds.h"
#include <linux/rtnetlink.h>
#include <net/if.h>
#include <sys/inotify.h>
#include <sys/socket.h>

enum { CHECK_LAN=1, CHECK_IDENTITY=2, CHECK_CHILD=4, DEADLINE=8, LOST=16 };
enum { TIMER, FILES, ROUTE, PIDFD };
struct events {
    struct watch_fds w;
    int files, route, run_dir, lease;
    unsigned iface, bursts;
};

#ifdef WEB_WATCH_ROUNDS
static unsigned timers, early, losses;
static void metrics(void)
{
    printf("METRIC %u %u %u\n", timers, early, losses);
}
#define COUNT(x) (++(x))
#else
#define COUNT(x) ((void)0)
#endif

static void events_off(struct events *ev)
{
    watch_close(&ev->w);
    if (ev->files >= 0) close(ev->files);
    if (ev->route >= 0) close(ev->route);
    ev->files = ev->route = -1;
}

static bool events_files(struct events *ev)
{
    const unsigned file = IN_CLOSE_WRITE|IN_MODIFY|IN_ATTRIB|IN_MOVE_SELF|
                          IN_DELETE_SELF|IN_DONT_FOLLOW;
    const unsigned dir = file|IN_ONLYDIR|IN_CREATE|IN_DELETE|IN_MOVED_TO|IN_MOVED_FROM;
    ev->files = inotify_init1(IN_CLOEXEC|IN_NONBLOCK);
    if (!watch_add(&ev->w, ev->files, FILES)) return false;
    ev->run_dir = inotify_add_watch(ev->files, ROOT "/run", dir);
    ev->lease = inotify_add_watch(ev->files, ROOT "/run/interface", file);
    if (ev->run_dir < 0 || ev->lease < 0 ||
        inotify_add_watch(ev->files, RUN, dir) < 0 ||
        inotify_add_watch(ev->files, STATE, dir) < 0) return false;
    unsigned first = 3;
    if (inotify_add_watch(ev->files, STATE "/native", dir) >= 0)
        first = 7;
    else if (errno != ENOENT) return false;
    for (unsigned i = first; i < first+3; ++i)
        if (inotify_add_watch(ev->files, paths[i], file) < 0) return false;
    return true;
}

#ifndef WEB_EVENTS_TEST
static bool events_open(struct events *ev, const struct expected *e)
{
    *ev = (struct events){.files=-1, .route=-1};
    if (!watch_open(&ev->w, TIMER) || !events_files(ev)) return false;
    ev->route = socket(AF_NETLINK, SOCK_RAW|SOCK_CLOEXEC|SOCK_NONBLOCK, NETLINK_ROUTE);
    struct sockaddr_nl addr = {.nl_family = AF_NETLINK,
                               .nl_groups = RTMGRP_LINK|RTMGRP_IPV4_IFADDR};
    if (ev->route < 0 || bind(ev->route, (struct sockaddr *)&addr, sizeof(addr)) ||
        !watch_add(&ev->w, ev->route, ROUTE)) return false;
    ev->iface = if_nametoindex(e->device);
    if (!ev->iface) return false;
    (void)watch_child(&ev->w, (pid_t)atoi(e->child), PIDFD);
    return true;
}
#endif

static unsigned changed_files(const struct events *ev, const void *buf, size_t size)
{
    unsigned mask = 0;
    while (size) {
        struct inotify_event note;
        if (size < sizeof(note)) return LOST;
        memcpy(&note, buf, sizeof(note));
        if (note.len > size-sizeof(note) ||
            (note.mask & (IN_Q_OVERFLOW|IN_IGNORED|IN_UNMOUNT|IN_DELETE_SELF|IN_MOVE_SELF)))
            return LOST;
        const char *name = (const char *)buf+sizeof(note);
        if (note.len && !memchr(name, 0, note.len)) return LOST;
        if (note.wd == ev->run_dir) {
            if (!note.len || !strcmp(name, "interface")) mask |= CHECK_LAN;
            if (!note.len || !strcmp(name, "revival-observer-service")) mask |= CHECK_IDENTITY;
        } else if (note.wd == ev->lease) {
            mask |= CHECK_LAN;
        } else {
            mask |= CHECK_IDENTITY;
        }
        size -= sizeof(note)+note.len;
        buf = name+note.len;
    }
    return mask;
}

static unsigned changed_route(const struct events *ev, void *buf, int size)
{
    unsigned mask = 0;
    for (struct nlmsghdr *h = buf; NLMSG_OK(h, size); h = NLMSG_NEXT(h, size)) {
        if (h->nlmsg_type == RTM_NEWADDR || h->nlmsg_type == RTM_DELADDR) {
            if (h->nlmsg_len < NLMSG_LENGTH(sizeof(struct ifaddrmsg))) return LOST;
            struct ifaddrmsg *info = NLMSG_DATA(h);
            if (info->ifa_index == ev->iface && info->ifa_family == AF_INET) mask |= CHECK_LAN;
        } else if (h->nlmsg_type == RTM_NEWLINK || h->nlmsg_type == RTM_DELLINK) {
            if (h->nlmsg_len < NLMSG_LENGTH(sizeof(struct ifinfomsg))) return LOST;
            struct ifinfomsg *info = NLMSG_DATA(h);
            if ((unsigned)info->ifi_index == ev->iface) {
                if (h->nlmsg_type == RTM_DELLINK) return LOST;
                mask |= CHECK_LAN;
            }
        } else if (h->nlmsg_type != NLMSG_NOOP) return LOST;
    }
    return size ? LOST : mask;
}

static unsigned drain_one(const struct events *ev, unsigned tag)
{
    if (tag == PIDFD) return CHECK_CHILD;
    if (tag == TIMER) return watch_expired(&ev->w) ? DEADLINE : LOST;
    _Alignas(struct nlmsghdr) unsigned char buf[8192];
    if (tag == FILES) {
        ssize_t n = read(ev->files, buf, sizeof(buf));
        return n > 0 ? changed_files(ev, buf, (size_t)n) : LOST;
    }
    struct sockaddr_nl src = {0};
    socklen_t len = sizeof(src);
    ssize_t n = recvfrom(ev->route, buf, sizeof(buf), MSG_TRUNC, (struct sockaddr *)&src, &len);
    if (n <= 0 || (size_t)n > sizeof(buf) || len != sizeof(src) ||
        src.nl_family != AF_NETLINK || src.nl_pid != 0) return LOST;
    return changed_route(ev, buf, (int)n);
}

/* Never arm again on an early wake. Drop to the full periodic loop if
 * event processing cannot keep up. No attempt to reconstruct a lost delta. */
static unsigned events_wait(struct events *ev, bool arm)
{
    if (arm) {
        if (!watch_arm(&ev->w, 2000)) return LOST;
        ev->bursts = 0;
    }
    for (;;) {
        struct epoll_event ready[4];
        int n = epoll_wait(ev->w.ep, ready, 4, 2000);
        if (n == 0) return watch_expired(&ev->w) ? DEADLINE : LOST;
        if (n < 0 || ++ev->bursts > 16) return LOST;
        unsigned flags = 0;
        if (n > 1 || ready[0].data.u32 != TIMER) COUNT(early);
        for (int i = 0; i < n; ++i) {
            unsigned tag = ready[i].data.u32;
            if (tag != PIDFD && (ready[i].events & (EPOLLHUP|EPOLLERR))) return LOST;
            flags |= drain_one(ev, tag);
        }
        if (flags) return flags;
    }
}
#endif
