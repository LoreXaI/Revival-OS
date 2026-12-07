#define main broker_main
#include "admin-broker.c"
#undef main
#include <assert.h>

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
    upload_contract();
    const unsigned char native_network[MANAGEMENT_HEADER_SIZE] = {
        MANAGEMENT_VERSION, MANAGEMENT_NATIVE_NETWORK_STATUS, 192, 168, 1, 40, 0x24, 0xe3,
    };
    assert(exchange(native_network, sizeof(native_network), uid, gid) == ADMIN_DENIED);
    puts("PASS known request, different UID/GID, oversized packet, unknown operation and version");
}
