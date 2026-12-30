#include <sys/wait.h>
/* Included only by the negative suite in an isolated 48 MiB tmpfs guest. */
static int control(const char *arg)
{
    check(!access("/mnt/guest.sh",R_OK));
    if(!strcmp(arg,"fill")){
        int fd=open("filler",O_WRONLY|O_CREAT|O_EXCL,0600);
        check(fd>=0);
        for(unsigned j=0;j<4095-32;j++) check(write(fd,buf,4096)==4096);
        check(close(fd)==0);
        return 0;
    }
    memset(buf,0x39,sizeof(buf));
    if(!strcmp(arg,"reset")){
        int fd=open("out",O_WRONLY|O_TRUNC);
        check(fd>=0 && fsync(fd)==0 && close(fd)==0);
        puts("RESET OK");
        return 0;
    }
    if(!strcmp(arg,"full")){
        int fd=open("out",O_WRONLY|O_SYNC);
        check(fd>=0);
        ssize_t got=write(fd,buf,262144);
        if(got>0){
            check(got<=131072);
            got=write(fd,buf,4096);
        }
        check(got<0 && errno==ENOSPC);
        (void)close(fd);
        puts("ENOSPC OK");
        return 0;
    }
    if(!strcmp(arg,"prefix")){
        int fd=open("out",O_RDONLY);
        check(fd>=0);
        ssize_t got=read(fd,buf,sizeof(buf));
        check(got==131072);
        for(ssize_t i=0;i<got;i++) check(buf[i]==0x39);
        check(close(fd)==0);
        puts("PREFIX OK");
        return 0;
    }
    if(!strcmp(arg,"unaligned")){
        memset(buf,0x71,sizeof(buf));
        int fd=open("out",O_WRONLY|O_SYNC);
        check(fd>=0 && pwrite(fd,buf,65539,1)==65539 && fsync(fd)==0);
        check(close(fd)==0);
        return 0;
    }
    if(!strcmp(arg,"duo")){
        pid_t id=fork();
        check(id>=0);
        int fd=open("out",O_WRONLY);
        memset(buf,id ? 17 : 51,sizeof(buf));
        check(fd>=0 && pwrite(fd,buf,M,id ? 0 : M)==M);
        check(fsync(fd)==0 && close(fd)==0);
        if(id){
            int st;
            check(waitpid(id,&st,0)==id && WIFEXITED(st) && !WEXITSTATUS(st));
        }
        return 0;
    }
    int odd=!strcmp(arg,"oddverify");
    check(odd||!strcmp(arg,"duoverify"));
    int fd=open("out",O_RDONLY);
    check(fd>=0);
    for(int j=0;j<(odd ? 1:2);j++){
        int n=odd ? 65540:M;
        check(read(fd,buf,n)==n);
        for(int i=0;i<n;i++) if(buf[i]!=(odd ? (i?0x71:0) : (j?51:17))){printf("MISMATCH %d %d %u\n",j,i,buf[i]);return 1;}
    }
    check(!read(fd,buf,1) && close(fd)==0);
    printf("CONTROL %s OK\n",arg);
    return 0;
}
