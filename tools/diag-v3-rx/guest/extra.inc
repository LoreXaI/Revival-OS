#include <sys/wait.h>
#include <sys/mman.h>
#include <stdlib.h>
/* Separate files and repeated changes to a pinned inode. */
static int extra(const char *action) {
    const char *path="/tmp/owner/root/out";
    if(!strcmp(action,"stress")) {
        int f=open("out",O_WRONLY|O_SYNC);
        int g=open("other",O_WRONLY|O_SYNC);
        int l=open(path,O_RDONLY);
        check(f>=0 && g>=0 && l>=0);
        pid_t c=fork(); check(c>=0);
        if(!c) {
            memset(buf,0x55,262144);
            for(unsigned k=0;k<16;k++) check(write(g,buf,262144)==262144);
            check(!fsync(g) && !close(g));
            _exit(0);
        }
        int st;
        for(unsigned k=0;k<16;k++){
            memset(buf,0x80+k,262144);
            check(write(f,buf,262144)==262144);
            check(pread(l,buf,262144,k*262144)==262144);
            for(unsigned j=0;j<262144;j++) check(buf[j]==0x80+k);
        }
        check(!fsync(f) && !close(f) && !close(g) && !close(l));
        check(waitpid(c,&st,0)==c && WIFEXITED(st) && !WEXITSTATUS(st));
        puts("TWO-FILES OK");
        return 0;
    }
    if(!strcmp(action,"other")){
        int g=open("other",O_RDONLY); check(g>=0);
        for(unsigned k=0;k<4;k++){
            check(read(g,buf,M)==M);
            for(unsigned j=0;j<M;j++) check(buf[j]==0x55);
        }
        check(!read(g,buf,1) && !close(g));
        puts("OTHER OK"); return 0;
    }
    if(!strcmp(action,"live")){
        int f=open("out",O_WRONLY|O_SYNC|O_TRUNC);
        check(f>=0);
        int gate[2]; check(!pipe(gate));
        pid_t c=fork(); check(c>=0);
        if(!c) {
            memset(buf,0x5a,262144);
            check(write(f,buf,262144)==262144);
            check(write(gate[1],"A",1)==1);
            for(unsigned k=1;k<24;k++) check(write(f,buf,262144)==262144);
            check(!fsync(f) && !close(f));
            _exit(0);
        }
        int st;
        check(!close(gate[1]) && read(gate[0],buf,1)==1);
        int r=open(path,O_RDWR); check(r>=0);
        unsigned seen=0;
        for(unsigned i=0;i<32;i++){
            ssize_t n=pread(r,buf,4096,0);
            check(n==4096);
            for(int j=0;j<4096;j++) check(buf[j]==0x5a);
            seen++;
            if(i==6)check(!ftruncate(r,131072));
            if(i==16)check(!unlink(path));
        }
        check(waitpid(c,&st,0)==c && WIFEXITED(st) && !WEXITSTATUS(st));
        check(!close(f));
        struct stat sb;
        check(!fstat(r,&sb) && sb.st_nlink==0 && seen==32);
        for(off_t k=0;k<sb.st_size;k+=4096) {
            check(pread(r,buf,4096,k)==4096);
            check(buf[0]==0 || buf[0]==0x5a);
            for(int j=1;j<4096;j++) check(buf[j]==buf[0]);
        }
        check(!close(r)); puts("LIVE OK"); return 0;
    }
    return 1;
}
