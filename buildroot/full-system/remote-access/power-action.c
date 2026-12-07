#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <jansson.h>
#include <signal.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#ifndef RUN
#define RUN "/run"
#endif
#ifndef BOOT_ID
#define BOOT_ID "/proc/sys/kernel/random/boot_id"
#endif
#ifndef ORDERLY_POWER
#define ORDERLY_POWER "/usr/sbin/revival-orderly-power"
#endif
#ifndef CONTROL_UID
#define CONTROL_UID 0
#endif
#ifndef POWER_DELAY
#define POWER_DELAY 2
#endif

#define RUNTIME RUN "/revival-power-action"
#define MAX_REQUEST 512

static char *const environment[] = {
    "PATH=/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL=C", NULL
};

static int respond(json_t *payload, int status)
{
    if (!payload) return 4;
    int written = json_dumpf(payload, stdout, JSON_COMPACT | JSON_ENSURE_ASCII);
    json_decref(payload);
    return written == 0 && putchar('\n') != EOF ? status : 4;
}

static int fail(int status, const char *code, const char *message)
{
    return respond(json_pack("{s:s,s:s}", "error", code, "message", message), status);
}

static bool boot_id(char *boot)
{
    const char *hex = "0123456789abcdef";
    FILE *file = fopen(BOOT_ID, "re");
    if (!file) return false;
    bool ok = fgets(boot, 39, file) && strlen(boot) == 37 && boot[36] == '\n' &&
              fgetc(file) == EOF && !ferror(file);
    fclose(file);
    if (!ok) return false;
    for (size_t i = 0; i < 36; ++i)
        if (i == 8 || i == 13 || i == 18 || i == 23) {
            if (boot[i] != '-') return false;
        } else if (!strchr(hex, boot[i])) {
            return false;
        }
    boot[36] = 0;
    return true;
}

static int private_directory(void)
{
    if (mkdir(RUNTIME, 0700) < 0 && errno != EEXIST) return -1;
    int dir = open(RUNTIME, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    struct stat info;
    if (dir >= 0 && (fstat(dir, &info) < 0 || info.st_uid != CONTROL_UID || info.st_gid != getegid() ||
                     (info.st_mode & 07777) != 0700)) {
        close(dir);
        return -1;
    }
    return dir;
}

static int reap(pid_t child)
{
    int status;
    pid_t result;
    do {
        result = waitpid(child, &status, 0);
    } while (result < 0 && errno == EINTR);
    return result == child && WIFEXITED(status) ? WEXITSTATUS(status) : -1;
}

static bool can_poweroff(void)
{
    pid_t child = fork();
    if (child == 0) {
        int null = open("/dev/null", O_RDWR);
        if (null < 0 || dup2(null, STDIN_FILENO) < 0 || dup2(null, STDOUT_FILENO) < 0 ||
            dup2(null, STDERR_FILENO) < 0)
            _exit(1);
        if (null > STDERR_FILENO)
            close(null);
        char *const args[] = {ORDERLY_POWER, "can-poweroff", NULL};
        execve(args[0], args, environment);
        _exit(127);
    }
    return child > 0 && reap(child) == 0;
}

static bool phase_allowed(const char *phase)
{
    static const char *const phases[] = {
        "idle", "checking", "quiescing", "stopping-services", "unmounting-volumes",
        "volumes-unmounted", "rebooting", "safe-poweroff", "error",
    };
    for (size_t i = 0; i < sizeof(phases) / sizeof(phases[0]); ++i)
        if (!strcmp(phase, phases[i])) return true;
    return false;
}

static bool read_status(char *phase, char *step)
{
    char line[192];
    const char prefix[] = "REVIVAL_POWER phase=";
    FILE *input = popen(ORDERLY_POWER " status 2>/dev/null", "r");
    if (!input) return false;
    bool valid = fgets(line, sizeof(line), input) && strchr(line, '\n') && fgetc(input) == EOF;
    int result = pclose(input);
    if (!valid || !WIFEXITED(result) || strncmp(line, prefix, sizeof(prefix) - 1)) return false;

    if (sscanf(line + sizeof(prefix) - 1, "%31[a-z-] step=%31[a-z-]", phase, step) < 1 ||
        !phase_allowed(phase)) return false;
    return WEXITSTATUS(result) == 0 || (!strcmp(phase, "error") && *step);
}

static int status(const char *boot, int lock_fd)
{
    char phase[32] = "";
    char step[32] = "";
    if (!read_status(phase, step))
        return fail(4, "unavailable", "Lo stato di arresto ordinato non è disponibile.");
    if (flock(lock_fd, LOCK_EX | LOCK_NB) < 0 &&
        (!strcmp(phase, "idle") || !strcmp(phase, "safe-poweroff") || !strcmp(phase, "error"))) {
        strcpy(phase, "queued");
        strcpy(step, "waiting");
    }
    return respond(json_pack("{s:s,s:s,s:s,s:{s:b,s:b,s:b}}",
                             "boot", boot, "phase", phase, "step", step,
                             "capabilities", "prepare", 1, "reboot", 1, "poweroff", can_poweroff()), 0);
}

static bool pending_transition(void)
{
    struct stat info;
    return lstat(RUN "/revival-network-edit/pending", &info) == 0 ||
           lstat(RUN "/revival-remote-access/pending", &info) == 0;
}

static bool supplied(const char *action, const char *boot)
{
    char request[MAX_REQUEST + 1];
    size_t length = fread(request, 1, sizeof(request), stdin);
    if (!length || length > MAX_REQUEST || ferror(stdin)) return false;
    json_auto_t *payload = json_loadb(request, length, JSON_REJECT_DUPLICATES, NULL);
    json_t *submitted_boot = json_object_get(payload, "boot");
    json_t *confirmation = json_object_get(payload, "confirmation");
    return json_object_size(payload) == 2 && json_string_length(submitted_boot) == strlen(boot) &&
           json_string_length(confirmation) == strlen(action) &&
           !strcmp(json_string_value(submitted_boot), boot) &&
           !strcmp(json_string_value(confirmation), action);
}

static void worker(int ready, int dir, int lock, const char *action)
{
    struct sigaction defaults = {.sa_handler = SIG_DFL};
    if (setsid() < 0 || sigemptyset(&defaults.sa_mask) < 0 ||
        sigaction(SIGHUP, &defaults, NULL) < 0 || sigaction(SIGTERM, &defaults, NULL) < 0 ||
        sigaction(SIGINT, &defaults, NULL) < 0) _exit(1);

    int log = openat(dir, "result.log", O_WRONLY | O_CREAT | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK, 0600);
    int null = open("/dev/null", O_RDWR | O_CLOEXEC);
    struct stat info;
    if (log < 0 || fstat(log, &info) < 0 || !S_ISREG(info.st_mode) || info.st_uid != CONTROL_UID ||
        info.st_gid != getegid() || info.st_nlink != 1 || (info.st_mode & 07777) != 0600 ||
        ftruncate(log, 0) < 0 || null < 0 || dup2(null, STDIN_FILENO) < 0 ||
        dup2(log, STDOUT_FILENO) < 0 || dup2(log, STDERR_FILENO) < 0)
        _exit(1);
    close(log);
    close(null);
    close(dir);

    /* Keep the queue lock while the native command runs, without passing it through exec. */
    if (write(ready, "1", 1) != 1) _exit(1);
    close(ready);
    struct timespec delay = {.tv_sec = POWER_DELAY};
    while (nanosleep(&delay, &delay) < 0 && errno == EINTR) {}
    if (pending_transition()) {
        close(lock);
        _exit(1);
    }
    pid_t child = fork();
    if (child == 0) {
        char *const args[] = {ORDERLY_POWER, (char *)action, NULL};
        execve(args[0], args, environment);
        _exit(127);
    }
    int result = child > 0 ? reap(child) : -1;
    close(lock);
    _exit(result == 0 ? 0 : 1);
}

static bool enqueue(int dir, int lock, const char *action)
{
    int signal_pipe[2];
    if (pipe2(signal_pipe, O_CLOEXEC) < 0) return false;
    pid_t child = fork();
    if (child == 0) {
        close(signal_pipe[0]);
        worker(signal_pipe[1], dir, lock, action);
    }
    close(signal_pipe[1]);
    char ready;
    ssize_t bytes;
    do {
        bytes = read(signal_pipe[0], &ready, 1);
    } while (bytes < 0 && errno == EINTR);
    close(signal_pipe[0]);
    if (child <= 0) return false;
    if (bytes == 1 && ready == '1') return true;
    (void)reap(child);
    return false;
}

int main(int argc, char **argv)
{
    umask(077);
    if (argc != 2 || (strcmp(argv[1], "status") && strcmp(argv[1], "prepare") &&
                      strcmp(argv[1], "reboot") && strcmp(argv[1], "poweroff")))
        return fail(2, "invalid-request", "Azione di alimentazione non valida.");
    if (geteuid() != CONTROL_UID)
        return fail(4, "unavailable", "Il controllo di alimentazione non è disponibile.");
    char boot[39];
    if (!boot_id(boot)) return fail(4, "unavailable", "Il boot ID non è disponibile.");
    const char *action = argv[1];
    bool query = !strcmp(action, "status");
    if (!query && !supplied(action, boot))
        return fail(2, "invalid-request", "Conferma o boot ID non validi.");
    if (!strcmp(action, "poweroff") && !can_poweroff())
        return fail(4, "unavailable", "Lo spegnimento automatico non è disponibile su questo NAS.");

    int dir = private_directory();
    int lock = dir >= 0 ? openat(dir, "lock", O_RDWR | O_CREAT | O_CLOEXEC | O_NOFOLLOW, 0600) : -1;
    if (lock < 0) return fail(4, "unavailable", "Il blocco di alimentazione non è disponibile.");
    if (query) return status(boot, lock);
    int management = open(RUN "/revival-management-transition.lock",
                          O_RDWR | O_CREAT | O_NOFOLLOW | O_CLOEXEC, 0600);
    if (management < 0 || flock(management, LOCK_EX | LOCK_NB) < 0 ||
        flock(lock, LOCK_EX | LOCK_NB) < 0 || pending_transition())
        return fail(3, "busy", "È in corso una transizione di rete, SSH o alimentazione.");
    char phase[32] = "", step[32] = "";
    if (!read_status(phase, step)) return fail(4, "unavailable", "Stato di arresto non verificabile.");
    if (strcmp(phase, "idle") && strcmp(phase, "error") && strcmp(phase, "safe-poweroff"))
        return fail(3, "busy", "È in corso un arresto del sistema.");
    if (!enqueue(dir, lock, action))
        return fail(4, "unavailable", "Impossibile avviare l'arresto ordinato.");
    return respond(json_pack("{s:b,s:s,s:s}", "accepted", 1, "boot", boot, "action", action), 0);
}
