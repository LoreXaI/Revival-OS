#define _GNU_SOURCE
#define _FILE_OFFSET_BITS 64
#include "completed-file.h"
#include <errno.h>
#include <fcntl.h>
#include <stdlib.h>
#include <unistd.h>

/* Called via wxExecute(argv) inside the unprivileged jail, after aMule's
 * successful completion event. The configured incoming directory is a
 * single component under /storage and is mounted by the root launcher.
 */
int main(int argc, char **argv)
{
    const char *component = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789._-";
    if (getuid() != 454 || geteuid() != 454 || getgid() != 454 || argc != 4 ||
        !argv[1][0] || !strchr("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789", argv[1][0]) ||
        strlen(argv[1]) > 48 || argv[1][strspn(argv[1], component)] ||
        strncmp(argv[2], "/storage/", 9))
        return 1;
    const char *relative = argv[2] + 9;
    size_t dirlen = strlen(argv[1]);
    if (strncmp(relative, argv[1], dirlen) || relative[dirlen] != '/' ||
        !completed_name(relative + dirlen + 1))
        return 1;
    const char *name = relative + dirlen + 1;
    if (!argv[3][0] || argv[3][strspn(argv[3], "0123456789")])
        return 1;
    errno = 0;
    uintmax_t bytes = strtoumax(argv[3], NULL, 10);
    if (errno || !bytes)
        return 1;
    char directory[sizeof("/storage/") + NAME_MAX];
    snprintf(directory, sizeof(directory), "/storage/%s", argv[1]);
    int parent = open(directory, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (parent < 0)
        return 1;
    int fd = openat(parent, name, O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC);
    struct stat status;
    char record[COMPLETED_RECORD_MAX];
    if (fd < 0 || fstat(fd, &status) || status.st_mode != (S_IFREG | 0600) ||
        status.st_uid != 454 || status.st_gid != 454 || (uintmax_t)status.st_size != bytes)
        return 1;
    int len = completed_record(record, name, &status);
    if (len <= 0 || fsetxattr(fd, AMULE_COMPLETED_ATTRIBUTE, record, (size_t)len, 0) || fsync(fd)) {
        perror("aMule completion receipt");
        return 1;
    }
    return 0;
}
