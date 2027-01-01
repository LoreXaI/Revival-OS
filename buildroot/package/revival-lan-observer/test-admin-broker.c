#define execve fixture_execve
#define main broker_main
#include "admin-broker.c"
#undef main
#undef execve
#include <assert.h>

/* Never run a real storage helper from a broker test. */
static const char identify_body[] = "{\"disk\":\"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\",\"revision\":\"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb\",\"wake\":false}";
static int schedule_error;
static const char identify_reply[] = "{\"error\":\"wake_confirmation_required\"}";

int fixture_execve(const char *path, char *const argv[], char *const envp[])
{
    (void)envp;
    if (argv[5] && !strcmp(argv[5], "/usr/libexec/revival/smart-admin")) {
        assert(!strcmp(path,"/bin/busybox") && argv[6] && !argv[7]);
        if (!strcmp(argv[6],"smart-update") || !strcmp(argv[6],"smart-rollback"))
            assert(!strcmp(argv[4],"25"));
        char input[3];
        ssize_t size = read(STDIN_FILENO,input,sizeof input);
        if (!strcmp(argv[6],"smart-db")) assert(!size);
        else assert(size==2 && !memcmp(input,"{}",2));
        if (schedule_error) {
            dprintf(STDOUT_FILENO,"{\"ok\":false,\"error\":\"%s\"}\n",
                    schedule_error == 3 ? "busy" : "schedule_unavailable");
            _exit(schedule_error);
        }
        dprintf(STDOUT_FILENO,"{\"operation\":\"%s\"}\n",argv[6]);
        _exit(0);
    }
    const char *args[] = {"busybox", "timeout", "-k", "3", "30",
                          "/usr/libexec/revival/storage-layout", "identify"};
    assert(!strcmp(path, "/bin/busybox"));
    size_t i = 0;
    for (; i < sizeof(args) / sizeof(args[0]); ++i)
        assert(argv[i] && !strcmp(args[i], argv[i]));
    assert(!argv[i]);
    char body[sizeof(identify_body)];
    assert(read(STDIN_FILENO, body, sizeof(body)) == (ssize_t)sizeof(body) - 1);
    assert(!memcmp(body, identify_body, sizeof(body) - 1));
    assert(dprintf(STDOUT_FILENO, "%s\n", identify_reply) == (int)sizeof(identify_reply));
    _exit(3);
}

static void identify_contract(void)
{
    int sockets[2];
    assert(socketpair(AF_UNIX, SOCK_SEQPACKET, 0, sockets) == 0);
    unsigned char request[MANAGEMENT_HEADER_SIZE + sizeof(identify_body) - 1] = {
        MANAGEMENT_VERSION, MANAGEMENT_STORAGE_IDENTIFY,
    };
    memcpy(request + MANAGEMENT_HEADER_SIZE, identify_body, sizeof(identify_body) - 1);
    handle_management(sockets[1], request, sizeof(request), -1);
    unsigned char reply[CONFIG_MAX_REPLY + 1];
    assert(recv(sockets[0], reply, sizeof(reply), 0) == (ssize_t)sizeof(identify_reply));
    assert(reply[0] == CONFIG_CONFLICT);
    assert(!memcmp(reply + 1, identify_reply, sizeof(identify_reply) - 1));
    close(sockets[0]);
    close(sockets[1]);
}

static unsigned char exchange(const unsigned char *request, size_t size, uid_t uid, gid_t gid)
{
    int sockets[2];
    assert(socketpair(AF_UNIX, SOCK_SEQPACKET, 0, sockets) == 0);
    assert(send(sockets[0], request, size, 0) == (ssize_t)size);
    handle(sockets[1], uid, gid, 0);
    unsigned char result = 0;
    assert(recv(sockets[0], &result, sizeof(result), 0) == sizeof(result));
    close(sockets[0]);
    close(sockets[1]);
    return result;
}

static void smart_contract(void)
{
    static const char *names[] = {"smart-db", "smart-update", "smart-rollback",
        "smart-short-pause", "smart-long-pause", "smart-short-resume", "smart-long-resume"};
    int sockets[2];
    assert(socketpair(AF_UNIX,SOCK_SEQPACKET,0,sockets)==0);
    for (unsigned i=0; i<sizeof names/sizeof names[0]; i++) {
        unsigned char r[MANAGEMENT_HEADER_SIZE+2]={MANAGEMENT_VERSION, MANAGEMENT_SMART_DB+i};
        unsigned char reply[256];
        char expected[128];
        memcpy(r+MANAGEMENT_HEADER_SIZE,"[]",2);
        handle_management(sockets[1],r,sizeof r,-1);
        assert(recv(sockets[0],reply,sizeof reply,0)>1 && reply[0]==CONFIG_INVALID);
        memcpy(r+MANAGEMENT_HEADER_SIZE,"{}",2);
        handle_management(sockets[1],r,MANAGEMENT_HEADER_SIZE+(i ? 2 : 0),-1);
        int n=snprintf(expected,sizeof expected,"{\"operation\":\"%s\"}",names[i]);
        assert(recv(sockets[0],reply,sizeof reply,0)==n+1 && reply[0]==CONFIG_OK);
        assert(!memcmp(expected,reply+1,n));
        if (r[1] >= MANAGEMENT_SMART_SHORT_PAUSE) {
            for (schedule_error=3; schedule_error<=4; ++schedule_error) {
                handle_management(sockets[1],r,sizeof r,-1);
                n=snprintf(expected,sizeof expected,"{\"ok\":false,\"error\":\"%s\"}",
                           schedule_error == 3 ? "busy" : "schedule_unavailable");
                assert(recv(sockets[0],reply,sizeof reply,0)==n+1);
                assert(reply[0]==(schedule_error == 3 ? CONFIG_CONFLICT : CONFIG_UNAVAILABLE));
                assert(!memcmp(expected,reply+1,n));
            }
            schedule_error=0;
        }
    }
    close(sockets[0]);
    close(sockets[1]);
}

static void upload_contract(void)
{
    int file = memfd_create("test-torrent-upload", MFD_CLOEXEC | MFD_ALLOW_SEALING);
    assert(file >= 0 && !valid_upload(file, MANAGEMENT_TORRENT_UPLOAD));
    assert(ftruncate(file, MANAGEMENT_TORRENT_UPLOAD) == 0 && !valid_upload(file, MANAGEMENT_TORRENT_UPLOAD));
    assert(pwrite(file, "test", 4, 0) == 4);
    assert(fcntl(file, F_ADD_SEALS, MANAGEMENT_UPLOAD_SEALS) == 0 && valid_upload(file, MANAGEMENT_TORRENT_UPLOAD));
    assert(!valid_upload(file, MANAGEMENT_TLS_UPLOAD));
    assert(lseek(file, 44, SEEK_SET) == 44);
    int input = json_input(NULL, 0, file);
    char prefix[4];
    assert(input >= 0 && read(input, prefix, sizeof(prefix)) == sizeof(prefix));
    assert(!memcmp(prefix, "test", sizeof(prefix)) && lseek(file, 0, SEEK_CUR) == 44);
    close(input);
    close(file);

    file = memfd_create("test-torrent-upload-oversized", MFD_CLOEXEC | MFD_ALLOW_SEALING);
    assert(file >= 0 && ftruncate(file, MANAGEMENT_TORRENT_UPLOAD + 1) == 0);
    assert(fcntl(file, F_ADD_SEALS, MANAGEMENT_UPLOAD_SEALS) == 0 && !valid_upload(file, MANAGEMENT_TORRENT_UPLOAD));
    close(file);
}

int main(void)
{
    const unsigned char caps[] = {ADMIN_VERSION, ADMIN_CAPABILITIES, 0};
    const unsigned char invalid[] = {ADMIN_VERSION, 255};
    const unsigned char wrong_version[] = {255, ADMIN_CAPABILITIES};
    uid_t uid = geteuid();
    gid_t gid = getegid();
    assert(exchange(caps, 2, uid, gid) == ADMIN_OK);
    assert(exchange(caps, 2, uid + 1, gid) == ADMIN_DENIED);
    assert(exchange(caps, 2, uid, gid + 1) == ADMIN_DENIED);
    assert(exchange(caps, sizeof(caps), uid, gid) == ADMIN_INVALID);
    assert(exchange(invalid, sizeof(invalid), uid, gid) == ADMIN_INVALID);
    assert(exchange(wrong_version, sizeof(wrong_version), uid, gid) == ADMIN_INVALID);
    unsigned char tls[MANAGEMENT_HEADER_SIZE] = {MANAGEMENT_VERSION, MANAGEMENT_TLS_STATUS};
    assert(exchange(tls, sizeof(tls), uid, gid) == ADMIN_DENIED);
    const unsigned char ack[MANAGEMENT_HEADER_SIZE + 2] = {
        MANAGEMENT_VERSION, MANAGEMENT_STORAGE_ALERT_ACK,
        [MANAGEMENT_HEADER_SIZE] = '{', [MANAGEMENT_HEADER_SIZE + 1] = '}',
    };
    assert(exchange(ack, sizeof(ack), uid, gid) == ADMIN_DENIED);
    const unsigned char identify[MANAGEMENT_HEADER_SIZE + 2] = {
        MANAGEMENT_VERSION, MANAGEMENT_STORAGE_IDENTIFY,
        [MANAGEMENT_HEADER_SIZE] = '{', [MANAGEMENT_HEADER_SIZE + 1] = '}',
    };
    assert(exchange(identify, sizeof(identify), uid, gid) == ADMIN_DENIED);
    for (unsigned char op = MANAGEMENT_SMART_DB; op <= MANAGEMENT_SMART_LONG_RESUME; ++op) {
        unsigned char r[MANAGEMENT_HEADER_SIZE + 2] = {MANAGEMENT_VERSION, op};
        memcpy(r + MANAGEMENT_HEADER_SIZE, "{}", 2);
        assert(exchange(r, MANAGEMENT_HEADER_SIZE + (management_read(op) ? 0 : 2), uid, gid) == ADMIN_DENIED);
    }
    identify_contract();
    smart_contract();
    upload_contract();
    const unsigned char native_network[MANAGEMENT_HEADER_SIZE] = {
        MANAGEMENT_VERSION, MANAGEMENT_NATIVE_NETWORK_STATUS, 192, 168, 1, 40, 0x24, 0xe3,
    };
    assert(exchange(native_network, sizeof(native_network), uid, gid) == ADMIN_DENIED);
    puts("PASS known request, different UID/GID, oversized packet, unknown operation and version");
}
