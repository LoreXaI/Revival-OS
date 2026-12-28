/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Independent process, hot local files. One unit = 64 KiB read, written and checked. */
#define UNITS 384
struct score {
    uint64_t stamp[UNITS], cpu, started;
};
static struct score *prepare(int fd, int *gate, pid_t *pid) {
    int ready[2], go[2];
    struct score *s = mmap(NULL, sizeof *s, PROT_READ|PROT_WRITE,
                           MAP_ANONYMOUS|MAP_SHARED,-1,0);
    CHECK(s!=MAP_FAILED && !pipe(ready) && !pipe(go));
    *pid=fork();
    CHECK(*pid>=0);
    if(!*pid){
        close(fd);
        close(go[1]); close(ready[0]);
        int src=memfd_create("input",MFD_CLOEXEC);
        int dst=memfd_create("output",MFD_CLOEXEC);
        CHECK(src>=0 && dst>=0);
        for(unsigned j=0;j<8;j++){
            memcpy(expected,&j,sizeof j);
            CHECK(write(src,expected,MIB)==MIB && write(dst,buf,MIB)==MIB);
        }
        uint64_t origin;
        CHECK(write(ready[1],"r",1)==1);
        CHECK(read(go[0],&origin,sizeof origin)==sizeof origin);
        s->started=ns()-origin;
        uint64_t before=cpu_time();
        for(unsigned j=0;j<UNITS;j++){
            unsigned slot=(j/16)%8;
            memcpy(expected,&slot,sizeof slot);
            { unsigned k=(j%16)*65536;
                off_t a=slot*MIB+k, b=((slot+j/128)%8)*MIB+k;
                CHECK(pread(src,buf,65536,a)==65536);
                CHECK(pwrite(dst,buf,65536,b)==65536);
                CHECK(pread(dst,buf,65536,b)==65536 && !memcmp(buf,expected+k,65536));
            }
            s->stamp[j]=ns()-origin;
        }
        s->cpu=cpu_time()-before;
        _exit(0);
    }
    close(go[0]); close(ready[1]);
    char signal;
    CHECK(read(ready[0],&signal,1)==1);
    close(ready[0]);
    *gate=go[1];
    return s;
}
