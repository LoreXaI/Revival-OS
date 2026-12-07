#define _GNU_SOURCE
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>

int main(int argc, char **argv)
{
    (void)argv;
    if (argc != 1 || geteuid() != 0)
        return 1;
    int fd = open("/var/lib/revival-state/storage-maintenance-journal",
                  O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (fd < 0)
        return 1;
    struct stat info;
    int failed = fstat(fd, &info) != 0 || info.st_uid != 0 || info.st_gid != 0 ||
                 (info.st_mode & 07777) != 0700 || syncfs(fd) != 0;
    return close(fd) != 0 || failed;
}
