/* Foreground Orion watchdog bench for a cold device with the PIC timer inactive. */
#define _GNU_SOURCE
#include <fcntl.h>
#include <linux/watchdog.h>
#include <signal.h>
#include <stdio.h>
#include <string.h>
#include <sys/file.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <unistd.h>

#ifndef WD_SYS
#define WD_SYS "/sys/class/watchdog/watchdog0"
#define WD_DEVICE "/dev/watchdog0"
#define WD_RUN "/run/revival-supervision"
#define WD_INIT "/proc/1/stat"
#define WD_BENCH_UID 0
#endif

static volatile sig_atomic_t stopping;

static void stop_request(int signum)
{
    (void)signum;
    stopping = 1;
}

static int read_line(const char *path, char *line, size_t size)
{
    FILE *stream = fopen(path, "re");
    if (!stream)
        return 0;
    int valid = fgets(line, size, stream) && strchr(line, '\n') &&
                fgetc(stream) == EOF && !ferror(stream);
    fclose(stream);
    return valid;
}

static int matches(const char *path, const char *value)
{
    char line[64];
    return read_line(path, line, sizeof(line)) && !strcmp(line, value);
}

static int system_can_feed(void)
{
    char line[4096];
    if (!read_line(WD_INIT, line, sizeof(line)))
        return 0;
    char *name_end = strrchr(line, ')');
    return name_end && name_end[1] == ' ' && name_end[2] &&
           name_end[3] == ' ' && strchr("RSI", name_end[2]);
}

static int expected_device(struct stat *character, int *timeout)
{
    char line[64];
    unsigned int major_id, minor_id;
    int consumed;
    return matches(WD_SYS "/identity", "Orion Watchdog\n") &&
           matches(WD_SYS "/nowayout", "0\n") &&
           matches(WD_SYS "/state", "inactive\n") &&
           matches(WD_SYS "/pretimeout", "0\n") &&
           read_line(WD_SYS "/timeout", line, sizeof(line)) &&
           sscanf(line, "%d%n", timeout, &consumed) == 1 &&
           !strcmp(line + consumed, "\n") && *timeout >= 8 && *timeout <= 60 &&
           read_line(WD_SYS "/dev", line, sizeof(line)) &&
           sscanf(line, "%u:%u%n", &major_id, &minor_id, &consumed) == 2 &&
           !strcmp(line + consumed, "\n") &&
           lstat(WD_DEVICE, character) == 0 && S_ISCHR(character->st_mode) &&
           character->st_rdev == makedev(major_id, minor_id);
}

static int control_allowed(void)
{
    return !stopping && access(WD_RUN "/shutdown", F_OK) &&
           access(WD_RUN "/maintenance", F_OK);
}

int main(int argc, char **argv)
{
    if (argc != 2 || strcmp(argv[1], "--bench-orion-pic-inactive") ||
        geteuid() != WD_BENCH_UID) {
        fputs("Expected an explicit administrator-run Orion bench with PIC timer inactive.\n", stderr);
        return 2;
    }
    struct stat runtime;
    if (lstat(WD_RUN, &runtime) || !S_ISDIR(runtime.st_mode) ||
        runtime.st_uid != WD_BENCH_UID || (runtime.st_mode & 0022)) {
        fputs("Trusted runtime directory unavailable.\n", stderr);
        return 1;
    }
    int lock = open(WD_RUN "/watchdog.lock", O_CLOEXEC | O_NOFOLLOW | O_CREAT | O_RDWR, 0600);
    if (lock < 0 || flock(lock, LOCK_EX | LOCK_NB)) {
        fputs("Orion bench already owned or lock unavailable.\n", stderr);
        return 1;
    }
    struct sigaction action = {.sa_handler = stop_request};
    sigemptyset(&action.sa_mask);
    if (sigaction(SIGTERM, &action, NULL) || sigaction(SIGINT, &action, NULL) ||
        sigaction(SIGHUP, &action, NULL))
        return 1;

    struct stat expected;
    int expected_timeout;
    if (!control_allowed() || !system_can_feed() || !expected_device(&expected, &expected_timeout)) {
        fputs("Orion bench preflight failed. Device was not opened.\n", stderr);
        return 1;
    }
    int device = open(WD_DEVICE, O_WRONLY | O_CLOEXEC | O_NOFOLLOW);
    if (device < 0) {
        perror("open Orion watchdog");
        return 1;
    }
    struct stat actual;
    struct watchdog_info info;
    int timeout;
    int healthy = !fstat(device, &actual) && S_ISCHR(actual.st_mode) &&
                  actual.st_rdev == expected.st_rdev &&
                  !ioctl(device, WDIOC_GETSUPPORT, &info) &&
                  !strncmp((char *)info.identity, "Orion Watchdog", sizeof(info.identity)) &&
                  (info.options & WDIOF_MAGICCLOSE) && (info.options & WDIOF_KEEPALIVEPING) &&
                  !ioctl(device, WDIOC_GETTIMEOUT, &timeout) && timeout == expected_timeout &&
                  matches(WD_SYS "/state", "active\n");
    if (!healthy)
        fputs("Orion ABI did not match the bench contract.\n", stderr);
    if (healthy) {
        fprintf(stderr, "Orion bench armed, kernel timeout %d s.\n", timeout);
        while (control_allowed()) {
            if (system_can_feed() && ioctl(device, WDIOC_KEEPALIVE, 0)) {
                perror("Orion keepalive");
                healthy = 0;
                break;
            }
            sleep(2);
        }
    }

    int disable = WDIOS_DISABLECARD;
    int disarmed = !ioctl(device, WDIOC_SETOPTIONS, &disable);
    if (!disarmed)
        disarmed = write(device, "V", 1) == 1;
    if (close(device) || !disarmed || !matches(WD_SYS "/state", "inactive\n")) {
        fputs("Orion disarm could not be verified by the driver.\n", stderr);
        return 1;
    }
    fputs("Orion watchdog driver reports inactive.\n", stderr);
    return healthy ? 0 : 1;
}
