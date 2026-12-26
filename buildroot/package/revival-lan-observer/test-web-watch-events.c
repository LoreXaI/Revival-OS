/* SPDX-License-Identifier: GPL-3.0-or-later
 * Build inside test-web-watch.py only. Files and timer use local syscalls.
 * RTM messages are buffers, with no route socket or PID observation.
 */
#define WEB_WATCH_FIXTURE 1
#define WEB_WATCH_ROUNDS 1
#define WEB_EVENTS_TEST 1
#define main fixture_main
#include "web-watch.c"
#undef main
#include "web-watch-events.h"
#include <assert.h>

static void file(const char *path, const char *content)
{
    FILE *f = fopen(path, "w");
    assert(f && fputs(content, f) >= 0 && !fclose(f));
}

static void routes(struct events *ev)
{
    struct {
        struct nlmsghdr h;
        struct ifaddrmsg ip;
    } addr = { .h = { .nlmsg_len = NLMSG_LENGTH(sizeof(addr.ip)),
                       .nlmsg_type = RTM_NEWADDR },
               .ip = { .ifa_family = AF_INET, .ifa_index = 7 } };
    ev->iface = 7;
    assert(changed_route(ev, &addr, sizeof(addr)) == CHECK_LAN);
    addr.h.nlmsg_type = RTM_DELADDR;
    assert(changed_route(ev, &addr, sizeof(addr)) == CHECK_LAN);
    addr.ip.ifa_index = 8;
    assert(changed_route(ev, &addr, sizeof(addr)) == 0);
    addr.h.nlmsg_type = NLMSG_OVERRUN;
    assert(changed_route(ev, &addr, sizeof(addr)) == LOST);
    addr.h.nlmsg_type = NLMSG_ERROR;
    assert(changed_route(ev, &addr, sizeof(addr)) == LOST);
    struct {
        struct nlmsghdr h;
        struct ifinfomsg link;
    } link = { .h = { .nlmsg_len = NLMSG_LENGTH(sizeof(link.link)),
                       .nlmsg_type = RTM_NEWLINK }, .link = { .ifi_index = 7 } };
    assert(changed_route(ev, &link, sizeof(link)) == CHECK_LAN);
    assert(changed_route(ev, &link, sizeof(link)-1) == LOST);
    link.h.nlmsg_type = RTM_DELLINK;
    assert(changed_route(ev, &link, sizeof(link)) == LOST);
}

int main(int argc, char **argv)
{
    assert(argc == 11);
    const struct expected e = {argv[1], argv[2], argv[3], argv[4], argv[5],
                               argv[6], argv[7], argv[8], argv[9], argv[10]};
    struct events ev = {.files=-1, .route=-1};
    assert(watch_open(&ev.w, TIMER));
    assert(events_files(&ev));
    assert(lan(&e) && identity(&e) && listener(&e));
    assert(!watch_child(&ev.w, 0, PIDFD));
    assert(drain_one(&ev, PIDFD) == CHECK_CHILD);
    routes(&ev);
    struct inotify_event note = {.mask=IN_Q_OVERFLOW, .wd=-1};
    assert(changed_files(&ev,&note,sizeof(note)) == LOST);
    note.mask=IN_IGNORED;
    assert(changed_files(&ev,&note,sizeof(note)) == LOST);
    note.mask=IN_CREATE;
    note.len=4;
    assert(changed_files(&ev,&note,sizeof(note)) == LOST);
    /* A regular notification does not reset the already armed deadline. */
    assert(watch_arm(&ev.w, 1000));
    file(ROOT "/run/interface", "invalid\n");
    assert(events_wait(&ev, false) == CHECK_LAN);
    assert(!lan(&e));
    struct itimerspec ts;
    assert(!timerfd_gettime(ev.w.timer, &ts) && !ts.it_value.tv_sec &&
           ts.it_value.tv_nsec > 0);
    file(STATE "/server.crt", "different\n");
    assert(events_wait(&ev, false) == CHECK_IDENTITY);
    assert(!identity(&e));
    file(ROOT "/run/unrelated", "unrelated");
    assert(watch_arm(&ev.w, 10));
    assert(events_wait(&ev, false) == DEADLINE);
    ++timers;
    file(RUN "/listener-trial", "pending");
    assert(events_wait(&ev, true) == CHECK_IDENTITY);
    assert(!identity(&e));
    file(RUN "/stop", "yes");
    assert(events_wait(&ev, false) == CHECK_IDENTITY);
    ev.bursts = 16;
    file(RUN "/stop", "again");
    assert(events_wait(&ev, false) == LOST);
    events_off(&ev);
    ++losses;
    assert(ev.w.ep == -1 && ev.w.timer == -1 && ev.files == -1);
    /* Replacement must force reconciliation, including identical content. */
    assert(watch_open(&ev.w, TIMER) && events_files(&ev));
    file(ROOT "/replacement", "different\n");
    assert(!rename(ROOT "/replacement", STATE "/server.crt"));
    assert(events_wait(&ev, true) == LOST);
    events_off(&ev);
    assert(!unlink(ROOT "/run/interface"));
    assert(watch_open(&ev.w, TIMER) && !events_files(&ev));
    events_off(&ev);
    assert(timers==1 && early>=4 && losses==1);
    metrics();
    return 0;
}
