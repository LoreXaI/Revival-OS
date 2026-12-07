#define _GNU_SOURCE
#include <arpa/inet.h>
#include <crypt.h>
#include <fcntl.h>
#include <grp.h>
#include <ifaddrs.h>
#include <net/if.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/stat.h>
#include <termios.h>
#include <unistd.h>

#define BUSYBOX "/usr/libexec/revival/telnet/busybox"
#define SESSION "/usr/libexec/revival/telnet-session"
#define IDENTITY "/var/lib/revival-state/remote-telnet.secret"
#define TELNET_UID 453
#define TELNET_GID 453

static bool private_ipv4(uint32_t address)
{
    address = ntohl(address);
    return address >> 24 == 10 || address >> 20 == 0xac1 || address >> 16 == 0xc0a8;
}

static bool local_peer(void)
{
    struct sockaddr_in own, peer;
    socklen_t local_length = sizeof(own), peer_length = sizeof(peer);
    if (getsockname(STDIN_FILENO, (struct sockaddr *)&own, &local_length) != 0 ||
        getpeername(STDIN_FILENO, (struct sockaddr *)&peer, &peer_length) != 0 ||
        own.sin_family != AF_INET || peer.sin_family != AF_INET ||
        !private_ipv4(own.sin_addr.s_addr) || !private_ipv4(peer.sin_addr.s_addr)) return false;

    struct ifaddrs *interfaces = NULL;
    if (getifaddrs(&interfaces) != 0) return false;
    bool valid = false;
    for (struct ifaddrs *item = interfaces; item; item = item->ifa_next) {
        if (!item->ifa_addr || item->ifa_addr->sa_family != AF_INET || !item->ifa_netmask ||
            (strcmp(item->ifa_name, "eth0") && strcmp(item->ifa_name, "eth1")) ||
            !(item->ifa_flags & IFF_UP)) continue;
        const struct sockaddr_in *ip = (const struct sockaddr_in *)item->ifa_addr;
        const struct sockaddr_in *mask = (const struct sockaddr_in *)item->ifa_netmask;
        if (own.sin_addr.s_addr == ip->sin_addr.s_addr &&
            (own.sin_addr.s_addr & mask->sin_addr.s_addr) ==
            (peer.sin_addr.s_addr & mask->sin_addr.s_addr)) {
            valid = true;
            break;
        }
    }
    freeifaddrs(interfaces);
    return valid;
}

static bool load_hash(char *hash, size_t size)
{
    int file = open(IDENTITY, O_RDONLY | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK);
    if (file < 0) return false;
    struct stat info;
    ssize_t length = fstat(file, &info) == 0 && S_ISREG(info.st_mode) &&
                     info.st_uid == 0 && info.st_gid == 0 && info.st_nlink == 1 &&
                     (info.st_mode & 07777) == 0600 && info.st_size < (off_t)size ?
                     read(file, hash, size - 1) : -1;
    close(file);
    if (length < 4 || strncmp(hash, "$6$", 3) || hash[length - 1] != '\n') return false;
    hash[length - 1] = 0;
    return strspn(hash, "$./0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ") ==
           (size_t)length - 1;
}

static bool authorized(void)
{
    char saved[128];
    if (!isatty(STDIN_FILENO) || !load_hash(saved, sizeof(saved))) return false;
    struct termios current, hidden;
    if (tcgetattr(STDIN_FILENO, &current) != 0) return false;
    hidden = current;
    hidden.c_lflag &= (tcflag_t)~ECHO;
    if (tcsetattr(STDIN_FILENO, TCSANOW, &hidden) != 0) return false;
    char password[74] = {0};
    if (fputs("Password laboratorio: ", stdout) < 0 || fflush(stdout) != 0) return false;
    alarm(45);
    size_t length = 0;
    while (length < sizeof(password) - 1) {
        char value;
        if (read(STDIN_FILENO, &value, 1) != 1 || value == '\n' || value == '\r') break;
        password[length++] = value;
    }
    alarm(0);
    (void)tcsetattr(STDIN_FILENO, TCSANOW, &current);
    putchar('\n');
    char *encoded = length >= 12 && length <= 72 && strlen(password) == length ? crypt(password, saved) : NULL;
    explicit_bzero(password, sizeof(password));
    bool ok = false;
    if (encoded && strlen(encoded) == strlen(saved)) {
        unsigned int differing = 0;
        for (size_t i = 0; saved[i]; ++i) differing |= (unsigned char)(encoded[i] ^ saved[i]);
        ok = differing == 0;
    }
    explicit_bzero(saved, sizeof(saved));
    if (!ok) sleep(1);
    return ok;
}

int main(int argc, char **argv)
{
    if (geteuid() != 0) return 1;
    if (argc == 2 && !strcmp(argv[1], "connection")) {
        pid_t parent = getppid();
        if (parent <= 1 || prctl(PR_SET_PDEATHSIG, SIGTERM) != 0 ||
            getppid() != parent || !local_peer()) return 1;
        execl(BUSYBOX, "busybox", "telnetd", "-i", "-K", "-f", "/dev/null",
              "-l", SESSION, (char *)NULL);
        return 1;
    }
    if (argc != 1 || !authorized()) return 1;
    if (setgroups(0, NULL) != 0 ||
        setresgid(TELNET_GID, TELNET_GID, TELNET_GID) != 0 ||
        setresuid(TELNET_UID, TELNET_UID, TELNET_UID) != 0 ||
        prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) != 0 ||
        chdir("/tmp") != 0 || clearenv() != 0) return 1;

    umask(077);
    if (setenv("PATH", "/usr/bin:/bin", 1) != 0 || setenv("HOME", "/tmp", 1) != 0 ||
        setenv("USER", "revival-telnet", 1) != 0 || setenv("TERM", "vt100", 1) != 0)
        return 1;
    execl("/bin/sh", "sh", (char *)NULL);
    return 1;
}
