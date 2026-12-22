/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Exit 0 only for the managed IPv4 SMB listener. No process creation.
 * Test fixtures alone use a different compile-time path prefix. */
#define _GNU_SOURCE
#define _FILE_OFFSET_BITS 64
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#ifndef TEST_ROOT
#define TEST_ROOT ""
#endif
#define RECORD TEST_ROOT "/run/revival-smb/managed.pid"
#define TCP TEST_ROOT "/proc/net/tcp"

static bool digits(const char *s)
{
    return *s && !s[strspn(s, "0123456789")];
}

static bool managed_id(char path[PATH_MAX])
{
    int fd = open(RECORD, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0) return false;
    char data[32];
    struct stat s;
    ssize_t n = -1;
    if (fstat(fd, &s) == 0 && S_ISREG(s.st_mode))
        n = read(fd, data, sizeof(data));
    if (close(fd) || n < 2 || n == (ssize_t)sizeof(data) || n != s.st_size ||
        data[n-1] != '\n' || memchr(data, 0, (size_t)n)) return false;
    data[n-1] = 0;
    if (!digits(data) || data[0] == '0') return false;
    errno = 0;
    long id = strtol(data, NULL, 10);
    if (errno || id <= 1 || id > INT_MAX) return false;
    int m = snprintf(path, PATH_MAX, TEST_ROOT "/proc/%s", data);
    return m > 0 && m < PATH_MAX;
}

static bool executable(int proc)
{
    static const char *const candidates[] = {
        TEST_ROOT "/usr/sbin/smbd",
        TEST_ROOT "/usr/libexec/revival/samba-cesa/smbd",
        TEST_ROOT "/usr/libexec/revival/samba-s1/smbd"
    };
    struct stat exe, bin;
    if (fstatat(proc,"exe",&exe,0) || !S_ISREG(exe.st_mode)) return false;
    for (size_t i = 0; i < sizeof(candidates)/sizeof(*candidates); i++)
        if (!stat(candidates[i], &bin) && exe.st_dev == bin.st_dev &&
            exe.st_ino == bin.st_ino) return true;
    return false;
}

static bool owns(int proc, const char *inode)
{
    char expected[64];
    if (!digits(inode) || inode[0] == '0') return false;
    int len = snprintf(expected,sizeof(expected),"socket:[%s]",inode);
    if (len <= 0 || (size_t)len >= sizeof(expected)) return false;
    int fd = openat(proc,"fd",O_RDONLY | O_CLOEXEC | O_DIRECTORY | O_NOFOLLOW);
    if (fd < 0) return false;
    DIR *dir = fdopendir(fd);
    if (!dir) { close(fd); return false; }
    bool found = false;
    struct dirent *entry;
    while ((entry = readdir(dir))) {
        if (!digits(entry->d_name)) continue;
        char target[sizeof(expected)];
        ssize_t n = readlinkat(fd,entry->d_name,target,sizeof(target));
        if (n == len && !memcmp(target,expected,(size_t)len)) {
            found = true;
            break;
        }
    }
    return !closedir(dir) && found;
}

static bool listening(int proc, const char *address)
{
    char endpoint[14], line[1024];
    memcpy(endpoint, address, 8);
    memcpy(endpoint+8, ":01BD", 6);
    FILE *tcp = fopen(TCP, "re");
    if (!tcp) return false;
    bool ok = false;
    while (fgets(line,sizeof(line),tcp)) {
        if (!strchr(line,'\n')) break;
        char *save = NULL, *word = strtok_r(line," \t\n",&save);
        for (int i=1; word && i<=10; i++,word=strtok_r(NULL," \t\n",&save)) {
            if ((i==2 && strcmp(word,endpoint)) || (i==4 && strcmp(word,"0A"))) break;
            if (i==10 && owns(proc,word)) ok=true;
        }
        if (ok) break;
    }
    int error = ferror(tcp);
    return !fclose(tcp) && !error && ok;
}

int main(int argc, char **argv)
{
    char path[PATH_MAX], check[PATH_MAX];
    if (argc != 2 || strlen(argv[1]) != 8 ||
        strspn(argv[1],"0123456789ABCDEF") != 8 || !managed_id(path)) return 1;
    int proc = open(path, O_RDONLY | O_CLOEXEC | O_DIRECTORY | O_NOFOLLOW);
    if (proc < 0) return 1;
    bool ok = executable(proc) && listening(proc,argv[1]) && executable(proc) &&
              managed_id(check) && !strcmp(path,check);
    return close(proc) || !ok;
}
