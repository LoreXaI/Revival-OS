/* Signed test payload. Exercise the service, a session leader and its worker
 * with no knowledge of the package, marker or expected scheduling policy. */
#define _GNU_SOURCE
#include <errno.h>
#include <pthread.h>
#include <stdio.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <unistd.h>

static void *report(void *role)
{
    errno = 0;
    int value = getpriority(PRIO_PROCESS, 0);
    if (errno || dprintf(1, "%s %d %d %d\n", (char *)role, getpid(), getppid(), value) < 0)
        _exit(1);
    return NULL;
}

int main(void)
{
    report("service");
    for (int level = 0; level < 2; level++) {
        pid_t pid = fork();
        if (pid < 0)
            return 1;
        if (pid) {
            int status;
            return waitpid(pid, &status, 0) != pid || !WIFEXITED(status) || WEXITSTATUS(status);
        }
        if (!level && setsid() < 0)
            return 1;
        report(level ? "grandchild" : "child");
    }
    pthread_t thread;
    return pthread_create(&thread, NULL, report, "thread") || pthread_join(thread, NULL);
}
