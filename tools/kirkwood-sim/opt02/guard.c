#define _FILE_OFFSET_BITS 64
/* Disposable ARM guest only. File, anonymous pipe and local socket remain private. */
#define _GNU_SOURCE
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/sendfile.h>
#include <sys/socket.h>
#include <sys/wait.h>
#include <unistd.h>

#define K 1024
static char ref[256*K], buf[256*K];
static void check(int ok) { if (!ok) { perror("guard"); _exit(1); } }
static void receive(int fd, char *out, size_t count) {
    while(count) {
        ssize_t got=read(fd,out,count);
        check(got>0);
        out+=got;
        count-=got;
    }
}
int main(void) {
    int fd=open("/tmp/data/payload",O_RDONLY), pair[2], fds[2], status;
    check(fd>=0 && access("/mnt/guest.sh",R_OK)==0);
    int dst=open("/tmp/direct",O_RDWR|O_CREAT|O_EXCL,0600);
    check(dst>=0 && unlink("/tmp/direct")==0);
    check(setgid(65534)==0 && setuid(65534)==0);
    receive(fd,ref,sizeof(ref));
    check(socketpair(AF_UNIX,SOCK_STREAM,0,pair)==0);
    pid_t pid=fork();
    check(pid>=0);
    const int lens[]={256*K,64*K,256*K};
    if(!pid) {
        close(pair[0]);
        for(int i=0;i<3;i++) {
            receive(pair[1],buf,lens[i]);
            check(memcmp(buf,ref,lens[i])==0);
        }
        check(read(pair[1],buf,1)==0);
        _exit(0);
    }
    close(pair[1]);
    for(int i=0;i<3;i++) {
        off_t pos=0;
        check(sendfile(pair[0],fd,&pos,lens[i])==lens[i] && pos==lens[i]);
    }
    close(pair[0]);
    check(waitpid(pid,&status,0)==pid && status==0);
    off_t pos=0;
    check(sendfile(dst,fd,&pos,sizeof(ref))==(ssize_t)sizeof(ref));
    check(lseek(dst,0,SEEK_SET)==0);
    receive(dst,buf,sizeof(buf));
    check(memcmp(buf,ref,sizeof(buf))==0);
    check(pipe(fds)==0);
    check(fcntl(fds[0],F_GETPIPE_SZ)==64*K);
    for(int slots=16;slots<=64;slots*=4) {
        int wanted=slots*4096;
        int rc=fcntl(fds[0],F_SETPIPE_SZ,wanted);
        int actual=fcntl(fds[0],F_GETPIPE_SZ);
        check((rc==wanted && actual==wanted) || (rc<0 && slots==64 && actual==64*K));
        pos=0;
        int steps=0;
        while(pos<(off_t)sizeof(ref)) {
            off_t start=pos;
            ssize_t n=splice(fd,&pos,fds[1],NULL,sizeof(ref)-pos,0);
            check(n>0 && n<=actual && start+n==pos);
            receive(fds[0],buf+start,n);
            steps++;
        }
        check(memcmp(buf,ref,sizeof(buf))==0);
        printf("EXPLICIT %d %d %d %d\n",wanted,rc,actual,steps);
    }
    puts("GUARD-OK");
    return 0;
}
