/* Local integration test. Only three storage verbs and no real execve. */
#define _GNU_SOURCE
#include <syslog.h>
#include <assert.h>
#include <openssl/crypto.h>
#include <openssl/sha.h>
#include <time.h>
#define syslog(...) ((void)0)
#define execve fixture_execve
#define main unused_broker_main
#include "admin-broker.c"
#undef main
#undef execve

/* Session lookup, expiry and admin role use production code. Accounts and
 * the publication transaction are synthetic. No host account is read. */
static bool admin;
#include "lookup.inc"

void web_session_request(int fd, const unsigned char *r, size_t n)
{
    (void)fd; (void)r; (void)n;
    abort();
}

bool web_file_principal(const unsigned char r[WEB_HEADER], struct web_principal *who)
{
    (void)r; (void)who;
    abort();
}

static int bridge;
int fixture_execve(const char *path, char *const argv[], char *const envp[])
{
    (void)envp;
    const char *args[] = {"busybox", "timeout", "-k", "3", "120",
                          "/usr/libexec/revival/storage-layout"};
    assert(!strcmp(path, "/bin/busybox"));
    for (size_t i = 0; i < sizeof(args)/sizeof(*args); i++)
        assert(argv[i] && !strcmp(args[i], argv[i]));
    const char *action = argv[6];
    assert(action && !argv[7] && (!strcmp(action,"plan") ||
           !strcmp(action,"status") || !strcmp(action,"commit")));
    char data[CONFIG_MAX_REPLY + 3];
    size_t off = strlen(action) + 1;
    memcpy(data, action, off);
    ssize_t n = read(0, data + off, CONFIG_MAX_BODY + 1);
    assert(n >= 0 && n <= CONFIG_MAX_BODY);
    n += (ssize_t)off;
    assert(send(bridge, data, n, MSG_NOSIGNAL) == n);
    n = recv(bridge, data, sizeof(data), MSG_TRUNC);
    assert(n >= 2 && n <= (ssize_t)sizeof(data));
    assert(write(1, data + 1, n - 1) == n - 1);
    _exit((unsigned char)data[0]);
}

int main(int argc, char **argv)
{
    assert(argc == 3 && getuid() && geteuid() == getuid());
    alarm(45);
    bridge = atoi(argv[1]);
    admin = strcmp(argv[2], "viewer") != 0;
    struct session *s = &sessions[0];
    memset(s->token, 'a', sizeof(s->token));
    strcpy(s->user, "fixture");
    s->identity.uid = 3001;
    s->identity.administrator = admin;
    time_t now = current_time();
    assert(now > 0);
    s->idle = s->until = now + (strcmp(argv[2], "expired") ? 60 : 0);
    handle(0, 0, getgid(), getuid());
    return 0;
}
