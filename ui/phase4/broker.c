/* Local, non-root IPC harness. Only fixed, read-only fixture operations exist. */
#define _GNU_SOURCE

#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <limits.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <sys/un.h>
#include <time.h>
#include <unistd.h>

enum { VERSION = 1, STATUS = 1, VERIFY_BACKUP = 2 };
static const char socket_name[] = "revival.sock";
static volatile sig_atomic_t stopping;

static void request_stop(int signal_number)
{
    (void)signal_number;
    stopping = 1;
}

static void die(const char *operation)
{
    perror(operation);
    exit(EXIT_FAILURE);
}

static uid_t parse_uid(const char *number)
{
    char *tail;
    errno = 0;
    uintmax_t uid = strtoumax(number, &tail, 10);
    if (number[0] < '0' || number[0] > '9' || *tail || errno || (uintmax_t)(uid_t)uid != uid ||
        (uid_t)uid == (uid_t)-1) {
        fprintf(stderr, "Invalid UID.\n");
        exit(EXIT_FAILURE);
    }
    return (uid_t)uid;
}

static bool private_file(int fd, mode_t owner_mode, bool directory)
{
    struct stat info;
    if (fstat(fd, &info) < 0 || info.st_uid != geteuid() ||
        (info.st_mode & (S_ISUID | S_ISGID | S_ISVTX | 0777)) != owner_mode)
        return false;
    return directory ? S_ISDIR(info.st_mode) : S_ISREG(info.st_mode) && info.st_nlink == 1;
}

static bool check_fixture(int directory)
{
    int input = openat(directory, "backup.fixture", O_RDONLY | O_NONBLOCK | O_NOFOLLOW | O_CLOEXEC);
    if (input < 0)
        return false;

    static const char expected[] = "REVIVAL-BACKUP-FIXTURE\n";
    char found[sizeof(expected)];
    size_t count = 0;
    bool good = private_file(input, 0600, false);
    while (good && count < sizeof(found)) {
        ssize_t bytes = read(input, found + count, sizeof(found) - count);
        if (bytes < 0 && errno == EINTR)
            continue;
        if (bytes <= 0) {
            good = bytes == 0;
            break;
        }
        count += (size_t)bytes;
    }
    close(input);
    return good && count == sizeof(expected) - 1 && !memcmp(found, expected, count);
}

static bool append_audit(int audit, const struct ucred *peer, const char *verb, const char *result)
{
    char line[256];
    int length = snprintf(line, sizeof(line),
                          "{\"at_epoch\":%jd,\"uid\":%ju,\"gid\":%ju,\"pid\":%jd,"
                          "\"operation\":\"%s\",\"result\":\"%s\"}\n",
                          (intmax_t)time(NULL), (uintmax_t)peer->uid, (uintmax_t)peer->gid,
                          (intmax_t)peer->pid, verb, result);
    if (length <= 0 || (size_t)length >= sizeof(line))
        return false;
    ssize_t count;
    do {
        count = write(audit, line, (size_t)length);
    } while (count < 0 && errno == EINTR);
    return count == length && fdatasync(audit) == 0;
}

static void handle(int client, int directory, int audit, uid_t allowed_uid)
{
    struct ucred peer = {.pid = -1, .uid = (uid_t)-1, .gid = (gid_t)-1};
    socklen_t length = sizeof(peer);
    bool identified = getsockopt(client, SOL_SOCKET, SO_PEERCRED, &peer, &length) == 0 &&
                      length == sizeof(peer) && peer.pid > 0;
    unsigned char request[2];
    struct timeval timeout = {.tv_sec = 1};
    const char *operation = "invalid";
    const char *result = "malformed";
    if (!identified || peer.uid != allowed_uid) {
        operation = "none";
        result = "denied";
    } else if (setsockopt(client, SOL_SOCKET, SO_RCVTIMEO, &timeout, sizeof(timeout)) == 0 &&
               recv(client, request, sizeof(request), MSG_TRUNC) == (ssize_t)sizeof(request) &&
               request[0] == VERSION) {
        switch (request[1]) {
            case STATUS:
                operation = "status";
                result = "ok";
                break;
            case VERIFY_BACKUP:
                operation = "verify-backup-fixture";
                result = check_fixture(directory) ? "ok" : "fixture-mismatch";
                break;
            default:
                result = "unsupported";
                break;
        }
    }

    if (!append_audit(audit, &peer, operation, result))
        result = "audit-unavailable";
    char reply[96];
    int count = snprintf(reply, sizeof(reply), "{\"result\":\"%s\"}", result);
    if (count > 0 && (size_t)count < sizeof(reply))
        (void)send(client, reply, (size_t)count, MSG_NOSIGNAL | MSG_DONTWAIT);
}

int main(int argc, char **argv)
{
    if (argc != 3 || geteuid() == 0) {
        fprintf(stderr, "Usage as non-root: %s PRIVATE_DIRECTORY ALLOWED_UID\n", argv[0]);
        return EXIT_FAILURE;
    }
    uid_t allowed = parse_uid(argv[2]);
    int directory = open(argv[1], O_RDONLY | O_NOFOLLOW | O_DIRECTORY | O_CLOEXEC);
    if (directory < 0)
        die("open private directory");
    if (!private_file(directory, 0700, true)) {
        fprintf(stderr, "Directory must be owned by the current UID with mode 0700.\n");
        return EXIT_FAILURE;
    }
    if (fchdir(directory) < 0)
        die("fchdir");

    struct sigaction action = {.sa_handler = request_stop};
    sigemptyset(&action.sa_mask);
    if (sigaction(SIGTERM, &action, NULL) < 0 || sigaction(SIGINT, &action, NULL) < 0)
        die("sigaction");
    int server = socket(AF_UNIX, SOCK_SEQPACKET | SOCK_CLOEXEC, 0);
    if (server < 0)
        die("socket");
    struct sockaddr_un address = {.sun_family = AF_UNIX};
    memcpy(address.sun_path, socket_name, sizeof(socket_name));
    umask(0177);
    if (bind(server, (struct sockaddr *)&address, sizeof(address)) < 0)
        die("bind");
    int audit = openat(directory, "audit.jsonl", O_WRONLY | O_APPEND | O_CREAT |
                       O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC, 0600);
    if (audit < 0 || !private_file(audit, 0600, false)) {
        unlinkat(directory, socket_name, 0);
        fprintf(stderr, "Audit requires a regular private file owned by the broker.\n");
        return EXIT_FAILURE;
    }
    if (listen(server, 8) < 0) {
        unlinkat(directory, socket_name, 0);
        die("listen");
    }
    puts("ready");
    fflush(stdout);

    int status = EXIT_SUCCESS;
    while (!stopping) {
        int client = accept4(server, NULL, NULL, SOCK_CLOEXEC);
        if (client < 0) {
            if (errno == EINTR)
                continue;
            status = EXIT_FAILURE;
            break;
        }
        handle(client, directory, audit, allowed);
        close(client);
    }
    close(server);
    close(audit);
    if (unlinkat(directory, socket_name, 0) < 0)
        status = EXIT_FAILURE;
    close(directory);
    return status;
}
