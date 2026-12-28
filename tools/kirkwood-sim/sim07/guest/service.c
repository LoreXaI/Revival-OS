/* SIM-07. Runs as PID 1 only inside the isolated VersatilePB guest. */
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <errno.h>
#include <net/if.h>
#include <netinet/tcp.h>
#include <sched.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <sys/resource.h>
#include <sys/utsname.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

enum { N = 16, BYTES = 65536, CAP = 512 };
typedef long long ns;
struct sample {
    ns mono, cpu, user_us, system_us;
    long voluntary, involuntary;
};
struct trace {
    struct sample request[N], sink[N], begin[N], produced[N], sent[N];
#ifdef WAIT_PROFILE
    struct sample wake[N];
#endif
    struct sample worker[CAP+1];
    unsigned count, retx;
    volatile sig_atomic_t stop;
};

static void failed(int line)
{
    dprintf(1, "SIM07 FAIL line=%d errno=%d\n", line, errno);
    if (getpid() == 1) reboot(RB_AUTOBOOT);
    _exit(1);
}
#define check(expr) do { if (!(expr)) failed(__LINE__); } while (0)

static ns clock_ns(clockid_t clock)
{
    struct timespec t;
    check(clock_gettime(clock, &t) == 0);
    return (ns)t.tv_sec * 1000000000 + t.tv_nsec;
}

static struct sample stamp(void)
{
    ns mono = clock_ns(CLOCK_MONOTONIC);
    ns cpu = clock_ns(CLOCK_PROCESS_CPUTIME_ID);
    struct rusage r;
    check(getrusage(RUSAGE_SELF, &r) == 0);
    return (struct sample){mono, cpu,
        r.ru_utime.tv_sec * 1000000LL + r.ru_utime.tv_usec,
        r.ru_stime.tv_sec * 1000000LL + r.ru_stime.tv_usec,
        r.ru_nvcsw, r.ru_nivcsw};
}

/* The unit is process CPU time, including clock reads, not iterations. */
static void work(ns target)
{
    static volatile unsigned state = 1;
    do {
        unsigned x = state;
        for (int i = 0; i < 2048; ++i) x = 1664525u * x + 1013904223u;
        state = x;
    } while (clock_ns(CLOCK_PROCESS_CPUTIME_ID) < target);
}

static void transfer(int fd, void *buf, size_t size, int sending)
{
    char *p = buf;
    while (size) {
        ssize_t n = sending ? write(fd, p, size) : read(fd, p, size);
        check(n > 0);
        p += n;
        size -= (size_t)n;
    }
}

#ifdef WAIT_PROFILE
static void delay(ns until)
{
    struct timespec deadline = {until / 1000000000, until % 1000000000};
    int rc;
    do {
        rc = clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &deadline, NULL);
    } while (rc == EINTR);
    check(rc == 0);
}
#endif

static void server(int fd, struct trace *t, char arm)
{
    (void)arm;
    unsigned char data[BYTES];
    for (unsigned i = 0; i < N; ++i) {
        unsigned char id;
        transfer(fd, &id, 1, 0);
        check(id == i);
        t->begin[i] = stamp();
        work(t->begin[i].cpu + 80000000LL);
        t->produced[i] = stamp();
#ifdef WAIT_PROFILE
        ns wait = arm == 'A' ? 80000000LL : ((i+1) % 4 ? 0 : 320000000LL);
        if (wait) delay(t->produced[i].mono + wait);
        t->wake[i] = stamp();
#endif
        memset(data, id, BYTES);
        transfer(fd, data, BYTES, 1);
        t->sent[i] = stamp();
    }
    struct tcp_info info;
    socklen_t len = sizeof(info);
    check(getsockopt(fd, IPPROTO_TCP, TCP_INFO, &info, &len) == 0);
    t->retx = info.tcpi_total_retrans;
    close(fd);
    _exit(0);
}

static void competitor(int gate, struct trace *t)
{
    char start;
    transfer(gate, &start, 1, 0);
    close(gate);
    t->worker[0] = stamp();
    while (!t->stop) {
        unsigned n = t->count;
        check(n < CAP);
        work(t->worker[n].cpu + 20000000LL);
        t->worker[n+1] = stamp();
        t->count = n+1;
    }
    _exit(0);
}

static void reap(pid_t pid)
{
    int status;
    check(waitpid(pid, &status, 0) == pid && WIFEXITED(status) && WEXITSTATUS(status) == 0);
}

static void report(const char *event, unsigned i, struct sample s)
{
    printf("SIM07 %s %u %lld %lld %lld %lld %ld %ld\n", event, i,
           s.mono, s.cpu, s.user_us, s.system_us, s.voluntary, s.involuntary);
}

static void window(unsigned index, char arm)
{
    struct trace *t = mmap(NULL, sizeof(*t), PROT_READ|PROT_WRITE,
                           MAP_ANONYMOUS|MAP_SHARED, -1, 0);
    check(t != MAP_FAILED);
    memset(t, 0, sizeof(*t));
    int listener = socket(AF_INET, SOCK_STREAM, 0);
    struct sockaddr_in addr = {.sin_family=AF_INET, .sin_addr.s_addr=htonl(INADDR_LOOPBACK)};
    socklen_t len = sizeof(addr);
    check(bind(listener, (struct sockaddr *)&addr, len) == 0);
    check(getsockname(listener, (struct sockaddr *)&addr, &len) == 0);
    check(listen(listener, 1) == 0);
    int client = socket(AF_INET, SOCK_STREAM, 0);
    check(connect(client, (struct sockaddr *)&addr, len) == 0);
    int peer = accept(listener, NULL, NULL);
    check(peer >= 0);
    close(listener);
    int enable = 1;
    check(setsockopt(peer, IPPROTO_TCP, TCP_NODELAY, &enable, sizeof(enable)) == 0);
    check(setsockopt(client, IPPROTO_TCP, TCP_NODELAY, &enable, sizeof(enable)) == 0);

    pid_t service = fork();
    check(service >= 0);
    if (!service) { close(client); server(peer, t, arm); }
    close(peer);
    int gate[2];
    pid_t worker = -1;
#ifdef WAIT_PROFILE
    const int concurrent = 0;
#else
    const int concurrent = arm == 'B';
#endif
    if (concurrent) {
        check(pipe(gate) == 0);
        worker = fork();
        check(worker >= 0);
        if (!worker) { close(client); close(gate[1]); competitor(gate[0], t); }
        close(gate[0]);
    }

    unsigned char data[BYTES], expected[BYTES];
    for (unsigned char i = 0; i < N; ++i) {
        t->request[i] = stamp();
        if (!i && worker > 0) transfer(gate[1], &arm, 1, 1);
        transfer(client, &i, 1, 1);
        transfer(client, data, BYTES, 0);
        t->sink[i] = stamp();
        if (i == N-1) t->stop = 1;
        memset(expected, i, BYTES);
        check(!memcmp(data, expected, BYTES));
    }
    close(client);
    reap(service);
    if (worker > 0) { close(gate[1]); reap(worker); }
    /* A blocked send may finish after the corresponding sink. */
    printf("SIM07 WINDOW %u %c %u %u\n", index, arm, t->count, t->retx);
    for (unsigned i = 0; i < N; ++i) {
        report("request", i, t->request[i]);
        report("begin", i, t->begin[i]);
        report("produced", i, t->produced[i]);
#ifdef WAIT_PROFILE
        report("wake", i, t->wake[i]);
#endif
        report("sent", i, t->sent[i]);
        report("sink", i, t->sink[i]);
    }
    if (worker > 0)
        for (unsigned i = 0; i <= t->count; ++i) report("work", i, t->worker[i]);
    check(munmap(t, sizeof(*t)) == 0);
}

int main(void)
{
    if (getpid() != 1) return 1;
    struct utsname u;
    check(uname(&u) == 0 && !strncmp(u.machine, "armv5", 5) &&
          !strcmp(u.release, "6.12.119-arm926-md-lab"));
    check(mount("proc", "/proc", "proc", 0, NULL) == 0);
    int fd = socket(AF_INET, SOCK_DGRAM, 0);
    struct ifreq r = {.ifr_name="lo"};
    check(ioctl(fd, SIOCGIFFLAGS, &r) == 0);
    r.ifr_flags |= IFF_UP;
    check(ioctl(fd, SIOCSIFFLAGS, &r) == 0);
    close(fd);
    check(sched_getscheduler(0) == SCHED_OTHER && getpriority(PRIO_PROCESS, 0) == 0);
    printf("SIM07 BOOT %s %s\n", u.release, u.machine);
    printf("SIM07 EVENT index monotonic_ns cpu_ns user_us system_us nvcsw nivcsw\n");
    for (unsigned i = 0; i < 4; ++i) window(i, "ABBA"[i]);
    check(umount("/proc") == 0);
    puts("SIM07 CLOSED");
    fflush(stdout);
    reboot(RB_AUTOBOOT);
    return 1;
}
