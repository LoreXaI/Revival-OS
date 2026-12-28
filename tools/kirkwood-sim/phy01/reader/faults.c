/* Host/ARM test only. Never link to the deployable reader. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

static int fault(const char *id) {
    const char *s = getenv("FAULT");
    return s && !strcmp(s,id);
}
ssize_t __real_read(int,void *,size_t);
ssize_t __wrap_read(int fd,void *buf,size_t len) {
    if (fd==3 && fault("short")) return __real_read(fd,buf,len/2);
    if (fd==3 && fault("readerr")) { errno=EIO; return -1; }
    return __real_read(fd,buf,len);
}
int __real_mincore(void *,size_t,unsigned char *);
int __wrap_mincore(void *p,size_t n,unsigned char *vec) {
    static unsigned calls;
    if (++calls==(fault("before")?1u:fault("after")?2u:0u)) { errno=ENOMEM; return -1; }
    return __real_mincore(p,n,vec);
}
int __real_posix_fadvise64(int,off64_t,off64_t,int);
int __wrap_posix_fadvise64(int fd,off64_t off,off64_t len,int adv) {
    if (fault("hint")) return EOPNOTSUPP;
    return __real_posix_fadvise64(fd,off,len,adv);
}
int __real_fstat64(int,struct stat64 *);
int __wrap_fstat64(int fd,struct stat64 *st) {
    static unsigned calls;
    int rc=__real_fstat64(fd,st);
    if (fd==3 && !rc && ++calls==2 && fault("changed")) st->st_ino++;
    return rc;
}
int __real_close(int);
int __wrap_close(int fd) {
    int r=__real_close(fd);
    if (fd==3 && fault("close")) { errno=EIO; return -1; }
    return r;
}
