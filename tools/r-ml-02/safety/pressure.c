// Synthetic guest only. Keep 80 MiB of a striped 160 MiB mapping resident.
#define _GNU_SOURCE
#include <sys/mman.h>
#include <stdio.h>
#include <unistd.h>
#include <sys/wait.h>

int main(int argc, char **argv)
{
    size_t i, n = 160UL << 20;
    volatile unsigned char *p;
    int status;
    pid_t pid;
    if (argc != 2 || sysconf(_SC_PAGESIZE) != 4096) return 2;
    p = mmap(NULL, n, PROT_READ|PROT_WRITE, MAP_PRIVATE|MAP_ANONYMOUS, -1, 0);
    if (p == MAP_FAILED) return 3;
    for (i=0; i<n; i+=4096) p[i] = 37;
    for (i=0; i<n; i+=8192)
        if (madvise((void *)(p+i),4096,MADV_DONTNEED)) return 4;
    if (madvise((void *)p,n,MADV_DONTFORK)) return 5;
    pid = fork();
    if (!pid) {
        execl("/bin/sh","sh","-eu",argv[1],(char *)NULL);
        _exit(6);
    }
    if (pid<0 || waitpid(pid,&status,0)!=pid || !WIFEXITED(status) || WEXITSTATUS(status))
        return 7;
    for (i=4096; i<n; i+=8192) if (p[i]!=37) return 8;
    if (munmap((void *)p,n)) return 9;
    puts("STRIPED-OK 20480");
    return 0;
}
