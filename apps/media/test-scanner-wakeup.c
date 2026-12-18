/* Compile against the patched and configured MiniDLNA source tree. */
#define _GNU_SOURCE
#include <assert.h>
#include <errno.h>
#include <signal.h>
#include <sys/select.h>
#include <unistd.h>

volatile sig_atomic_t scan_requested;
volatile short int quitting;
static int waits, inject;

static void request(int sig)
{
    if (sig == SIGUSR2)
        scan_requested = 1;
    else
        quitting = 1;
}

static int at_wait(int nfds, fd_set *r, fd_set *w, fd_set *x,
                   const struct timespec *timeout, const sigset_t *mask)
{
    ++waits;
    assert(!scan_requested && !quitting && mask && !sigismember(mask, inject));
    assert(raise(inject) == 0);
    assert(!scan_requested && !quitting);
    return pselect(nfds, r, w, x, timeout, mask);
}

#define pselect at_wait
#include "select.c"
#undef pselect

void log_err(int level, enum _log_facility facility, char *file, int line, char *format, ...)
{
    (void)level; (void)facility; (void)file; (void)line; (void)format;
    abort();
}

int main(void)
{
    struct timeval timeout = { 895, 0 };
    struct sigaction action = { .sa_handler = request };
    sigemptyset(&action.sa_mask);
    assert(!event_module.init());
    alarm(3);
    const int signals[] = { SIGUSR2, SIGINT, SIGTERM };
    for (size_t i = 0; i < sizeof(signals) / sizeof(*signals); ++i) {
        inject = signals[i];
        waits = 0;
        assert(!sigaction(inject, &action, NULL));
        request(inject);
        assert(event_module.process(&timeout) == 0 && !waits);
        scan_requested = quitting = 0;
        assert(event_module.process(&timeout) == EINTR && waits == 1);
        assert(inject == SIGUSR2 ? scan_requested : quitting);
        sigset_t current;
        assert(!sigprocmask(SIG_SETMASK, NULL, &current) && !sigismember(&current, inject));
        scan_requested = quitting = 0;
    }
    alarm(0);
    event_module.fini();
    puts("PASS pending scan and stop, atomic wakeup and restored signal mask");
}
