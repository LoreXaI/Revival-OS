/* SPDX-License-Identifier: GPL-3.0-or-later
 * Synthetic relative fixture only. 3 = observed no-op, 75 = ordinary path.
 * Never starts, stops or signals anything; no real /run, /proc or network.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <unistd.h>

#define FLAGS (O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK)
static bool matches(int dir, const char *path, int fd, mode_t mode)
{
    struct stat s, v;
    return fstat(fd,&s)==0 && s.st_uid==getuid() && s.st_gid==getgid() &&
        s.st_mode==mode && (S_ISDIR(mode) || s.st_nlink==1) &&
        !fstatat(dir,path,&v,AT_SYMLINK_NOFOLLOW) &&
        s.st_ino==v.st_ino && s.st_dev==v.st_dev;
}

/* Same conservative EWOULDBLOCK principle as ETH-06 health_reader.
 * A busy lock does not prove process identity or service health. */
static bool worker_busy(int dir)
{
    int fd=openat(dir,"worker.lock",O_RDONLY|FLAGS);
    if (fd<0) return false;
    bool ok=matches(dir,"worker.lock",fd,S_IFREG|0600) &&
        flock(fd,LOCK_EX|LOCK_NB)<0 && errno==EWOULDBLOCK &&
        matches(dir,"worker.lock",fd,S_IFREG|0600);
    return close(fd)==0 && ok;
}

static bool value(int dir, const char *path, char text[32])
{
    int fd=openat(dir,path,O_RDONLY|FLAGS);
    if (fd<0) return false;
    ssize_t n=matches(dir,path,fd,S_IFREG|0600) ? read(fd,text,32) : -1;
    char extra;
    bool ok=n>1 && n<32 && text[n-1]=='\n' && !memchr(text,'\n',n-1) &&
        !memchr(text,0,n) && read(fd,&extra,1)==0 && matches(dir,path,fd,S_IFREG|0600);
    if (ok) text[n-1]=0;
    return close(fd)==0 && ok;
}

static bool managed(int dir)
{
    char pid[32], exe[128];
    if (!value(dir,"managed.pid",pid) || pid[0]=='0' || !strcmp(pid,"1") ||
        strlen(pid)>7 || strspn(pid,"0123456789")!=strlen(pid))
        return false;
    int proc=open("mock-proc",FLAGS|O_RDONLY|O_DIRECTORY);
    if (proc<0) return false;
    int p=openat(proc,pid,FLAGS|O_RDONLY|O_DIRECTORY);
    bool ok=false;
    if (p>=0) {
        ssize_t n=readlinkat(p,"exe",exe,sizeof(exe));
        if (n>0 && n<(ssize_t)sizeof(exe)) {
            exe[n]=0;
            ok=!strcmp(exe,"/usr/sbin/smbd") ||
               !strcmp(exe,"/usr/libexec/revival/samba-cesa/smbd") ||
               !strcmp(exe,"/usr/libexec/revival/samba-s1/smbd");
        }
        if (close(p)) ok=false;
    }
    return close(proc)==0 && ok;
}

int main(int argc, char **argv)
{
    if (argc!=3 || access("synthetic-only",F_OK)) return 75;
    bool web=!strcmp(argv[1],"observer");
    if (web ? strcmp(argv[2],"managed") :
         (strcmp(argv[1],"smb") || (strcmp(argv[2],"read-only") && strcmp(argv[2],"read-write"))))
        return 75;
    int dir=open(argv[1],O_RDONLY|O_DIRECTORY|FLAGS);
    if (dir<0) return 75;
    const char *lock=web?"manage.lock":"lock";
    char mode[32];
    int fd=openat(dir,lock,O_RDONLY|FLAGS);
    bool ok=fd>=0 && matches(dir,lock,fd,S_IFREG|0600) &&
        flock(fd,LOCK_EX|LOCK_NB)==0 && value(dir,"recovery-intent",mode) &&
        !strcmp(mode,argv[2]) && (web ? worker_busy(dir) : managed(dir)) &&
        matches(dir,lock,fd,S_IFREG|0600) &&
        matches(AT_FDCWD,argv[1],dir,S_IFDIR|0700);
    if (fd>=0 && close(fd)) ok=false;
    return close(dir)==0 && ok ? 3 : 75;
}
