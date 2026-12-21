#ifndef REVIVAL_STORAGE_ADMISSION_H
#define REVIVAL_STORAGE_ADMISSION_H

#include <fcntl.h>
#include <stdio.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

/* Used by the two authenticated acquisition entry points. */
static inline int revival_acquisition_blocked(void)
{
    /* Match storage_guard while the previous gate is not authoritative. */
    if (access("/run/revival-storage-protection/pending", F_OK)==0 ||
        access("/run/revival-storage-protection/overflow", F_OK)==0)
        return 1;
    char line[96], extra;
    struct stat status;
    const int fd=open("/run/revival-storage-protection/gate",O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK);
    if (fd<0)
        return 0;
    ssize_t size=0;
    if (fstat(fd,&status)==0 && S_ISREG(status.st_mode) && status.st_uid==0 &&
        status.st_nlink==1 && (status.st_mode&0777)==0644)
        size=read(fd,line,sizeof(line)-1);
    close(fd);
    if (size<=0 || size==(ssize_t)sizeof(line)-1)
        return 0;
    line[size]='\0';
    long long stamp;
    int pause, index, maintenance, capacity, shutdown;
    struct timespec uptime;
    return sscanf(line,"v1 %lld %d %d %d %d %d %c",&stamp,&pause,&index,&maintenance,&capacity,&shutdown,&extra)==6 &&
        stamp>=0 && clock_gettime(CLOCK_BOOTTIME,&uptime)==0 && stamp<=uptime.tv_sec &&
        (pause==1 || ((capacity==1 || shutdown==1) && uptime.tv_sec-stamp<=330));
}

#endif
