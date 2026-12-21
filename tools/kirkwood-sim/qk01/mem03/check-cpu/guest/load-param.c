#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <unistd.h>

int main(int argc, char **argv)
{
    const char prefix[] = "/run/revival-xor-";
    const char suffix[] = "/async_xor.ko";
    const char digits[] = "0123456789abcdef";
    if (argc != 2) {
        return 2;
    }
    const char *path = argv[1];
    size_t i = sizeof(prefix) - 1;

    if (strlen(path) != i + 8 + sizeof(suffix) - 1 ||
        strncmp(path, prefix, i) || strspn(path + i, digits) != 8 ||
        strcmp(path + i + 8, suffix)) {
        fputs("Unexpected module path\n", stderr);
        return 2;
    }

    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0) {
        perror("open pinned async_xor.ko");
        return 3;
    }
    struct stat status;
    if (fstat(fd, &status) || !S_ISREG(status.st_mode) || status.st_nlink != 1 ||
        status.st_uid != 0 || status.st_gid != 0 || (status.st_mode & 0777) != 0600) {
        fputs("Unexpected module identity\n", stderr);
        close(fd);
        return 4;
    }

    int result = syscall(SYS_finit_module, fd, "mem03_cpu_check_p=1", 0);
    if (result < 0) {
        perror("finit_module");
        close(fd);
        return 5;
    }
    return close(fd) ? 6 : 0;
}
