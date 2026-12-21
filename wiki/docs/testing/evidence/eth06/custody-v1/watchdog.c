#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define MIB 1048576U
#define SIZE (49U * MIB)
#define MS 1000000LL

struct config {
    const char *name;
    int count, idle_ms, get_ms, session_ms;
};

struct state {
    int confirmed, current, frames;
    unsigned bytes;
    bool finishing;
    int64_t idle_end, get_end, session_end;
};

static int64_t ns(clockid_t clock)
{
    struct timespec value;
    if (clock_gettime(clock, &value))
        exit(125);
    return value.tv_sec * 1000000000LL + value.tv_nsec;
}

static void delay_ms(int ms)
{
    struct timespec delay = {ms / 1000, (ms % 1000) * MS};
    while (nanosleep(&delay, &delay) && errno == EINTR) {}
}

static const char *expired(const struct state *s, int64_t now)
{
    if (now >= s->session_end)
        return "session_timeout";
    if (s->current && now >= s->get_end)
        return s->bytes == SIZE ? "confirmation_missing" : "get_timeout";
    if (now >= s->idle_end)
        return s->current && s->bytes == SIZE ? "confirmation_missing" : "idle_timeout";
    return NULL;
}

static bool apply(struct state *s, const struct config *cfg, const char *line, int64_t now)
{
    char canonical[64];
    int seq, consumed = 0;
    unsigned bytes;
    if (s->finishing)
        return false;
    if (!strcmp(line, "END") && !s->current && s->confirmed == cfg->count) {
        s->finishing = true;
        s->frames++;
        return true;
    }
    seq = s->confirmed + 1;
    if (!s->current && seq <= cfg->count) {
        snprintf(canonical, sizeof(canonical), "B %d", seq);
        if (strcmp(line, canonical))
            return false;
        s->current = seq;
        s->bytes = 0;
        s->get_end = now + cfg->get_ms * MS;
    } else if (s->current && !strncmp(line, "P ", 2)) {
        if (sscanf(line, "P %6d %9u%n", &seq, &bytes, &consumed) != 2 || !consumed)
            return false;
        snprintf(canonical, sizeof(canonical), "P %d %u", seq, bytes);
        if (strcmp(line, canonical) || seq != s->current || bytes <= s->bytes || bytes > SIZE)
            return false;
        s->bytes = bytes;
    } else {
        snprintf(canonical, sizeof(canonical), "OK %d", s->current);
        if (!s->current || s->bytes != SIZE || strcmp(line, canonical))
            return false;
        s->confirmed++;
        s->current = 0;
    }
    s->frames++;
    s->idle_end = now + cfg->idle_ms * MS;
    return true;
}

static const char *watch(int fd, const struct config *cfg, struct state *s, int64_t start)
{
    char line[64], buffer[1024];
    size_t used = 0;
    s->idle_end = start + cfg->idle_ms * MS;
    s->session_end = start + cfg->session_ms * MS;
    for (;;) {
        struct pollfd p = {fd, POLLIN, 0};
        int64_t now = ns(CLOCK_MONOTONIC);
        const char *reason = expired(s, now);
        if (reason)
            return reason;
        int64_t next = s->idle_end < s->session_end ? s->idle_end : s->session_end;
        if (s->current && s->get_end < next)
            next = s->get_end;
        int ready = poll(&p, 1, (int)((next - now + MS - 1) / MS));
        if (ready < 0 && errno != EINTR)
            return "poll_error";
        if (ready <= 0)
            continue;
        ssize_t got = read(fd, buffer, sizeof(buffer));
        if (got < 0 && errno == EINTR)
            continue;
        if (got < 0)
            return "read_error";
        if (!got) {
            reason = expired(s, ns(CLOCK_MONOTONIC));
            if (reason)
                return reason;
            if (used)
                return "partial_frame";
            return s->finishing ? "complete" : "channel_eof";
        }
        for (ssize_t i = 0; i < got; i++) {
            reason = expired(s, now = ns(CLOCK_MONOTONIC));
            if (reason)
                return reason;
            if (buffer[i] == '\n') {
                line[used] = '\0';
                if (!apply(s, cfg, line, now))
                    return "protocol_error";
                used = 0;
            } else {
                if (buffer[i] < ' ' || buffer[i] > '~' || used == sizeof(line) - 1)
                    return "protocol_error";
                line[used++] = buffer[i];
            }
        }
    }
}

static pid_t own_resource(const char *file)
{
    int sync[2];
    if (pipe(sync))
        return -1;
    pid_t pid = fork();
    if (pid == 0) {
        close(sync[0]);
        close(STDIN_FILENO);
        close(STDOUT_FILENO);
        close(STDERR_FILENO);
        if (setpgid(0, 0))
            _exit(125);
        int resource = open(file, O_WRONLY | O_CREAT | O_EXCL, 0600);
        if (resource < 0)
            _exit(125);
        close(resource);
        pid_t descendant = fork();
        if (descendant < 0)
            _exit(125);
        if (descendant == 0)
            close(sync[1]);
        signal(SIGTERM, SIG_IGN);
        if (descendant && write(sync[1], "R", 1) != 1)
            _exit(125);
        close(sync[1]);
        for (;;)
            pause();
    }
    close(sync[1]);
    struct pollfd p = {sync[0], POLLIN, 0};
    char byte;
    bool ready = pid > 0 && poll(&p, 1, 2000) == 1 && read(sync[0], &byte, 1) == 1;
    close(sync[0]);
    if (ready)
        return pid;
    if (pid > 0) {
        kill(-pid, SIGKILL);
        kill(pid, SIGKILL);
    }
    return -1;
}

static bool cleanup(pid_t group, const char *dir, const char *file)
{
    if (group <= 1 || (kill(-group, SIGKILL) && errno != ESRCH))
        return false;
    const int64_t limit = ns(CLOCK_MONOTONIC) + 600 * MS;
    while (ns(CLOCK_MONOTONIC) < limit) {
        while (waitpid(-group, NULL, WNOHANG) > 0) {}
        if (kill(-group, 0) < 0 && errno == ESRCH)
            return unlink(file) == 0 && rmdir(dir) == 0 &&
                   access(dir, F_OK) < 0 && errno == ENOENT;
        delay_ms(2);
    }
    return false;
}

static int session(int fd, const struct config *cfg, const char *expected, int expected_gets, bool ssh)
{
    char dir[] = "/tmp/custody.XXXXXX";
    if (!mkdtemp(dir))
        return 2;
    char file[128];
    snprintf(file, sizeof(file), "%s/resource", dir);
    pid_t group = own_resource(file);
    if (group <= 1)
        return 2;
    if (ssh) {
        puts("READY");
        fflush(stdout);
    }
    int64_t start = ns(CLOCK_MONOTONIC), cpu = ns(CLOCK_PROCESS_CPUTIME_ID);
    struct state s = {0};
    const char *result = watch(fd, cfg, &s, start);
    int64_t active = ns(CLOCK_MONOTONIC) - start;
    int64_t observer = ns(CLOCK_PROCESS_CPUTIME_ID) - cpu;
    int64_t cleanup_start = ns(CLOCK_MONOTONIC);
    bool clean = cleanup(group, dir, file);
    int64_t cleanup_ns = ns(CLOCK_MONOTONIC) - cleanup_start;
    char receipt[256];
    snprintf(receipt, sizeof(receipt),
             "%s %s %d cleanup=%d frames=%d active_ns=%lld observer_cpu_ns=%lld cleanup_ns=%lld\n",
             cfg->name, result, s.confirmed, clean, s.frames, (long long)active,
             (long long)observer, (long long)cleanup_ns);
    if (ssh) {
        int f = open("/run/renewal-receipt", O_WRONLY | O_CREAT | O_EXCL, 0600);
        if (f < 0)
            return 2;
        ssize_t written = write(f, receipt, strlen(receipt));
        if (close(f) || written != (ssize_t)strlen(receipt))
            return 2;
    } else {
        fputs(receipt, stdout);
    }
    return clean && !strcmp(result, expected) && s.confirmed == expected_gets ? (ssh ? 1 : 0) : 2;
}

enum fault {
    NORMAL, STALL, INTERMITTENT, MISSING, LOST, ABSOLUTE, INVALID,
    PARTIAL, NO_FINISH, AFTER_FINISH, NO_PROGRESS
};

static void send_get(int fd, int seq, int delay, bool confirm)
{
    dprintf(fd, "B %d\n", seq);
    for (unsigned i = 1; i <= 7; i++) {
        delay_ms(delay);
        dprintf(fd, "P %d %u\n", seq, i == 7 ? SIZE : i * 8U * MIB);
    }
    if (confirm)
        dprintf(fd, "OK %d\n", seq);
}

static void component(int fd, int count, enum fault fault)
{
    switch (fault) {
    case NORMAL:
    case ABSOLUTE:
        for (int i = 1; i <= count; i++)
            send_get(fd, i, fault == NORMAL ? 12 : 32, true);
        dprintf(fd, "END\n");
        break;
    case STALL:
        send_get(fd, 1, 1, true);
        dprintf(fd, "B 2\nP 2 %u\n", 8U * MIB);
        delay_ms(650);
        break;
    case INTERMITTENT:
        send_get(fd, 1, 1, true);
        send_get(fd, 2, 140, true);
        break;
    case MISSING:
        send_get(fd, 1, 1, true);
        send_get(fd, 2, 1, false);
        delay_ms(650);
        break;
    case LOST:
        send_get(fd, 1, 1, true);
        dprintf(fd, "B 2\nP 2 %u\n", 8U * MIB);
        break;
    case INVALID:
        dprintf(fd, "B 1\nOK 1\n");
        break;
    case PARTIAL:
        dprintf(fd, "B 1\nP 1 ");
        break;
    case NO_FINISH:
        send_get(fd, 1, 1, true);
        break;
    case AFTER_FINISH:
        send_get(fd, 1, 1, true);
        dprintf(fd, "END\nEND\n");
        break;
    case NO_PROGRESS:
        dprintf(fd, "B 1\nP 1 1\nP 1 1\n");
        break;
    }
}

static int run(const struct config *cfg, enum fault fault, const char *expected, int expected_gets)
{
    int fds[2];
    if (pipe(fds))
        return 1;
    pid_t pid = fork();
    if (pid < 0)
        return 1;
    if (!pid) {
        close(fds[0]);
        component(fds[1], cfg->count, fault);
        close(fds[1]);
        _exit(0);
    }
    close(fds[1]);
    int rc = session(fds[0], cfg, expected, expected_gets, false);
    close(fds[0]);
    kill(pid, SIGKILL);
    if (waitpid(pid, NULL, 0) != pid)
        return 1;
    return rc;
}

int main(int argc, char **argv)
{
    if (argc != 2 || prctl(PR_SET_CHILD_SUBREAPER, 1, 0, 0, 0))
        return 2;
    signal(SIGPIPE, SIG_IGN);
    signal(SIGHUP, SIG_IGN);
    if (!strcmp(argv[1], "ssh")) {
        const struct config cfg = {"ssh", 5, 4000, 6000, 10000};
        return session(STDIN_FILENO, &cfg, "channel_eof", 0, true);
    }
    if (strcmp(argv[1], "suite"))
        return 2;
    const struct {
        struct config cfg;
        enum fault fault;
        const char *expected;
        int gets;
    } cases[] = {
        {{"pass1", 1, 120, 700, 3000}, NORMAL, "complete", 1},
        {{"pass5", 5, 120, 700, 3000}, NORMAL, "complete", 5},
        {{"pass10", 10, 120, 700, 3000}, NORMAL, "complete", 10},
        {{"pass20", 20, 120, 700, 3000}, NORMAL, "complete", 20},
        {{"stall", 5, 350, 700, 3000}, STALL, "idle_timeout", 1},
        {{"intermittent", 5, 350, 500, 3000}, INTERMITTENT, "get_timeout", 1},
        {{"unconfirmed", 5, 350, 700, 3000}, MISSING, "confirmation_missing", 1},
        {{"disconnect", 5, 500, 700, 3000}, LOST, "channel_eof", 1},
        {{"absolute", 20, 500, 700, 375}, ABSOLUTE, "session_timeout", 1},
        {{"early_confirm", 1, 500, 700, 3000}, INVALID, "protocol_error", 0},
        {{"partial", 1, 500, 700, 3000}, PARTIAL, "partial_frame", 0},
        {{"no_finish", 1, 500, 700, 3000}, NO_FINISH, "channel_eof", 1},
        {{"late_frame", 1, 500, 700, 3000}, AFTER_FINISH, "protocol_error", 1},
        {{"duplicate", 1, 500, 700, 3000}, NO_PROGRESS, "protocol_error", 0},
    };
    int rc = 0;
    for (size_t i = 0; i < sizeof(cases) / sizeof(*cases); i++)
        rc |= run(&cases[i].cfg, cases[i].fault, cases[i].expected, cases[i].gets);
    return rc;
}
