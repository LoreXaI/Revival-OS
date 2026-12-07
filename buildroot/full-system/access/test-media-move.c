/* Run as root on an isolated writable ext4 fixture (e.g. QEMU). */
#define _GNU_SOURCE
#define _FILE_OFFSET_BITS 64
#include "media-move.h"
#include "../../../apps/amule/completed-file.h"
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <grp.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/file.h>
#include <sys/wait.h>
#include <unistd.h>

#define DIR_FLAGS (O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC)
#define SHARE_UID 1000

static int directory(int parent, const char *name, mode_t mode)
{
    assert(mkdirat(parent, name, mode) == 0);
    int fd = openat(parent, name, DIR_FLAGS);
    assert(fd >= 0);
    return fd;
}

static ino_t file(int incoming, const char *name, bool complete)
{
    int fd = openat(incoming, name, O_RDWR | O_CREAT | O_EXCL, 0600);
    assert(fd >= 0);
    /* Sparse, to exercise ARM large-file ABI without copying a payload. */
    assert(ftruncate(fd, INT64_C(12298982562)) == 0);
    assert(fchown(fd, 454, 454) == 0);
    struct stat status;
    assert(fstat(fd, &status) == 0);
    if (complete) {
        char record[COMPLETED_RECORD_MAX];
        int len = completed_record(record, name, &status);
        assert(len > 0);
        assert(fsetxattr(fd, AMULE_COMPLETED_ATTRIBUTE, record, len, 0) == 0);
    }
    close(fd);
    return status.st_ino;
}

static int as_user(int directory_fd, const char *name, uid_t user, bool write)
{
    pid_t pid = fork();
    assert(pid >= 0);
    if (!pid) {
        assert(setgroups(0, NULL) == 0 && setgid(user) == 0 && setuid(user) == 0);
        int fd = openat(directory_fd, name, (write ? O_RDWR : O_RDONLY) | O_NOFOLLOW);
        _exit(fd < 0);
    }
    int status;
    assert(waitpid(pid, &status, 0) == pid && WIFEXITED(status));
    return WEXITSTATUS(status) == 0;
}

static int move(int stage, int source, int dest, int base, int branch, const char *name)
{
    bool committed = false;
    int result = media_file_move(stage, source, dest, base, branch, "incoming", "Video", name,
                                 SHARE_UID, &committed);
    assert((result == 0) == committed);
    return result;
}

int main(int argc, char **argv)
{
    assert(argc == 2 && geteuid() == 0);
    umask(0);
    int base = open(argv[1], DIR_FLAGS);
    assert(base >= 0);
    int branch = directory(base, "amule", 0711);
    int source = directory(branch, "incoming", 0700);
    assert(fchown(source, 454, 454) == 0);
    int dest = directory(base, "Video", 0755);
    umask(0117); /* The same mask inherited from admin-broker on the NAS. */
    int stage = media_stage_open(branch, source, true);
    assert(stage >= 0);
    assert(media_stage_open(branch, source, true) < 0 && errno == EAGAIN);
    struct stat st;
    assert(fstat(stage, &st) == 0 && st.st_mode == (S_IFDIR | 0700));
    int parent = openat(branch, ".revival-media-transfer", DIR_FLAGS);
    assert(parent >= 0 && fstat(parent, &st) == 0 && st.st_mode == (S_IFDIR | 0700));
    assert(fchmod(parent, 0600) == 0 && fchmod(stage, 0600) == 0);
    close(stage);
    stage = media_stage_open(branch, source, false);
    assert(stage >= 0 && fstat(stage, &st) == 0 && st.st_mode == (S_IFDIR | 0600));
    close(stage);
    stage = media_stage_open(branch, source, true);
    assert(stage >= 0 && fstat(stage, &st) == 0 && st.st_mode == (S_IFDIR | 0700));
    assert(fstat(parent, &st) == 0 && st.st_mode == (S_IFDIR | 0700));
    assert(fchmod(parent, 0770) == 0);
    assert(media_stage_open(branch, source, true) < 0 && errno == EPERM);
    assert(fchmod(parent, 0700) == 0);
    close(parent);
    umask(0);
    puts("PASS broker umask, recovery of old root-only stages, rejection of wider access");
    const char *name = "Film: 'A' \"B\" 50% %FILE.mkv";
    ino_t ino = file(source, name, true);
    assert(media_file_ready(source, name) && move(stage, source, dest, base, branch, name) == 0);
    assert(fstatat(dest, name, &st, 0) == 0 && st.st_ino == ino &&
           st.st_size == INT64_C(12298982562) && st.st_uid == SHARE_UID &&
           st.st_gid == 455 && st.st_mode == (S_IFREG | 0640));
    assert(fstatat(source, name, &st, 0) < 0 && errno == ENOENT);
    assert(as_user(dest, name, SHARE_UID, true) && as_user(dest, name, 455, false) &&
           !as_user(dest, name, 455, true) && !as_user(dest, name, 65534, false));
    assert(!as_user(source, name, SHARE_UID, false));
    puts("PASS same inode 12298982562 bytes; share RW, Media read, everyone else denied");
    ino_t duplicate = file(source, name, true);
    assert(move(stage, source, dest, base, branch, name) < 0 && errno == EEXIST);
    assert(fstatat(source, name, &st, 0) == 0 && st.st_ino == duplicate &&
           st.st_mode == (S_IFREG | 0600) && st.st_uid == 454 && st.st_gid == 454);
    assert(fstatat(dest, name, &st, 0) == 0 && st.st_ino == ino);
    file(source, "legacy.mkv", false);
    assert(symlinkat("legacy.mkv", source, "link.mkv") == 0);
    const char *bad[] = {"legacy.mkv", "link.mkv", "a.part", "../Video", "incoming/child.mkv"};
    for (size_t i = 0; i < sizeof(bad) / sizeof(*bad); i++)
        assert(move(stage, source, dest, base, branch, bad[i]) < 0 && errno == ENODATA);
    file(source, "hardlink.mkv", true);
    assert(linkat(source, "hardlink.mkv", source, "second.mkv", 0) == 0);
    assert(move(stage, source, dest, base, branch, "hardlink.mkv") < 0 && errno == ENODATA);
    file(source, "stale.mkv", true);
    int stale = openat(source, "stale.mkv", O_WRONLY);
    assert(stale >= 0 && ftruncate(stale, 42) == 0);
    close(stale);
    assert(move(stage, source, dest, base, branch, "stale.mkv") < 0 && errno == ENODATA);
    puts("PASS collision preserves both originals; unverifiable legacy, partial, symlink, hardlink and changed receipts refused");
    file(source, "interrupted.mkv", true);
    assert(renameat(source, "interrupted.mkv", stage, "interrupted.mkv") == 0);
    assert(fchownat(stage, "interrupted.mkv", SHARE_UID, 455, 0) == 0 &&
           fchmodat(stage, "interrupted.mkv", 0640, 0) == 0);
    close(stage);
    stage = media_stage_open(branch, source, false);
    assert(stage >= 0 && media_stage_recover(stage, source, SHARE_UID) == 0);
    assert(media_file_ready(source, "interrupted.mkv"));
    assert(renameat(base, "Video", base, "old-video") == 0);
    directory(base, "Video", 0755);
    assert(move(stage, source, dest, base, branch, "interrupted.mkv") < 0 && errno == ESTALE);
    assert(media_file_ready(source, "interrupted.mkv"));
    puts("PASS interrupted private stage recovered, concurrent destination reparent preserves the source");
    return 0;
}
