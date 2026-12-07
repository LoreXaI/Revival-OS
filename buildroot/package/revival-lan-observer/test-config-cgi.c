#define REVIVAL_ADMIN_RUNTIME "."
#define main config_cgi_main
#include "config-cgi.c"
#undef main

#include <assert.h>
#include <sys/wait.h>

static unsigned char query(const char *text, bool post)
{
    unsigned char domain[CONFIG_DOMAIN_SIZE] = {0};
    return parse_query(text, post, domain);
}

int main(void)
{
    assert(query("", false) == CONFIG_CATALOG);
    assert(query("domain=rtorrent", false) == CONFIG_GET);
    assert(query("action=rollback&domain=thermal", true) == CONFIG_ROLLBACK);
    assert(query("domain=samba&action=apply", true) == CONFIG_APPLY);
    assert(!query("domain=samba&action=apply", false));
    assert(!query("domain=samba", true));
    assert(!query("action=save", true));
    assert(!query("domain=samba&domain=nfs", false));
    assert(!query("domain=samba&action=save&action=apply", true));
    assert(!query("domain=thermal&", false));
    assert(!query("domain=%2e%2e", false));
    assert(!query("domain=abcdefghijklmnopqrstuvwxyzabcdef", false));

    assert(!setenv("HTTP_HOST", "nas.local:8443", 1));
    assert(!setenv("HTTP_ORIGIN", "https://nas.local:8443", 1));
    assert(!setenv("HTTP_X_REVIVAL_ADMIN", "1", 1));
    assert(!setenv("CONTENT_TYPE", "application/json", 1));
    assert(admin_json_origin());
    assert(!setenv("HTTP_ORIGIN", "https://other.local:8443", 1));
    assert(!admin_json_origin());
    assert(!setenv("HTTP_ORIGIN", "https://nas.local:8443", 1));
    assert(!unsetenv("HTTP_X_REVIVAL_ADMIN"));
    assert(!admin_json_origin());

    char temp[] = "/tmp/revival-config-cgi-XXXXXX";
    assert(mkdtemp(temp) && !chdir(temp));
    int listener = socket(AF_UNIX, SOCK_SEQPACKET | SOCK_CLOEXEC, 0);
    assert(listener >= 0);
    struct sockaddr_un address = {.sun_family = AF_UNIX, .sun_path = ADMIN_SOCKET};
    assert(bind(listener, (struct sockaddr *)&address, sizeof(address)) == 0);
    assert(listen(listener, 1) == 0);

    const char body[] = "{\"revision\":\"test\",\"values\":{\"ced\":true}}";
    const unsigned char reply_data[] = {CONFIG_CONFLICT, '{', '}', '\n'};
    pid_t child = fork();
    assert(child >= 0);
    if (child == 0) {
        int connection = accept(listener, NULL, NULL);
        assert(connection >= 0);
        unsigned char request[CONFIG_HEADER_SIZE + CONFIG_MAX_BODY] = {0};
        assert(recv(connection, request, sizeof(request), MSG_TRUNC) == (CONFIG_HEADER_SIZE + sizeof(body) - 1));
        assert(request[0] == CONFIG_RPC_VERSION && request[1] == CONFIG_SAVE);
        assert(!memcmp(request + 2, (char[CONFIG_DOMAIN_SIZE]){"samba"}, CONFIG_DOMAIN_SIZE));
        assert(!memcmp(request + CONFIG_HEADER_SIZE, body, sizeof(body) - 1));
        assert(send(connection, reply_data, sizeof(reply_data), MSG_NOSIGNAL) == sizeof(reply_data));
        close(connection);
        close(listener);
        _exit(EXIT_SUCCESS);
    }

    unsigned char request[CONFIG_HEADER_SIZE + sizeof(body) - 1] = {CONFIG_RPC_VERSION};
    request[1] = parse_query("domain=samba&action=save", true, request + 2);
    memcpy(request + CONFIG_HEADER_SIZE, body, sizeof(body) - 1);
    unsigned char response[1 + CONFIG_MAX_REPLY];
    assert(invoke(request, sizeof(request), response) == sizeof(reply_data));
    assert(!memcmp(response, reply_data, sizeof(reply_data)));
    assert(!strcmp(status(response[0]), "409 Conflict"));

    int exit_status;
    assert(waitpid(child, &exit_status, 0) == child && WIFEXITED(exit_status) && !WEXITSTATUS(exit_status));
    assert(!close(listener) && !unlink(ADMIN_SOCKET) && !chdir("/") && !rmdir(temp));
    puts("PASS configuration CGI query allowlist, origin check and bounded broker exchange");
}
