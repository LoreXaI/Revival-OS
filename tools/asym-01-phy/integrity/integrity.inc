/* Integrity only. 6 file bits, 2 round bits, 1 rewrite bit, 23 word bits.
 * Odd multiplier and xor-shift are bijections on uint32_t. Explicit LE.
 * An aligned 4-byte word has a distinct value everywhere in the fixture.
 */
#define SPECIMEN @FILE_ID@u
_Static_assert(WRITELEN <= (1u<<25), "word index overflow");
static unsigned char src[1*M],buf[1*M];
static void pattern(unsigned at, unsigned n, unsigned round, unsigned rewrite){
    uint32_t base=(SPECIMEN<<26)|((round-1u)<<24)|(rewrite<<23);
    for(unsigned j=0;j<n;j+=4){
        uint32_t v=(base|((at+j)>>2))*UINT32_C(2654435761);
        v^=v>>16;
        for(unsigned k=0;k<4 && j+k<n;k++)
            src[j+k]=(unsigned char)(v>>(k*8));
    }
}
int main(int argc,char **argv){
    check((argc==2||argc==4) && !access("/mnt/guest.sh",R_OK));
    if(argc==2 && !strcmp(argv[1],"storage")){
        struct statfs s;
        check(!statfs(".",&s) && s.f_type==0xef53 && s.f_bsize==4096);
        puts("BLOCK4096 OK");
        return 0;
    }
    check(argc==4);
    int wr=!strcmp(argv[1],"send");
    unsigned rewrite=!strcmp(argv[2],"rewrite");
    check(wr||!strcmp(argv[1],"verify"));
    check(rewrite||!strcmp(argv[2],"first"));
    check(argv[3][0]>='1' && argv[3][0]<='4' && !argv[3][1]);
    unsigned round=(unsigned)(argv[3][0]-'0');
    if(wr) ticks();
    uint64_t begin=now();
    int fd=open("out",(wr?O_WRONLY:O_RDONLY)|O_NOFOLLOW);
    check(fd>=0);
    struct stat st;
    check(!fstat(fd,&st) && S_ISREG(st.st_mode) && st.st_nlink==1);
    unsigned target=WRITELEN;
    if(wr) check(st.st_size==(off_t)(rewrite?target:0));
    for(unsigned i=0;i<target;){
        unsigned n=target-i;
        if(n>M)n=M;
        pattern(i,n,round,rewrite);
        if(wr) check(write(fd,src,n)==(ssize_t)n);
        else {
            check(read(fd,buf,n)==(ssize_t)n);
            for(unsigned k=0;k<n;k++) if(src[k]!=buf[k]){
                fprintf(stderr,"PATTERN_MISMATCH offset=%u\n",i+k);
                close(fd);
                return 2;
            }
        }
        i+=n;
    }
    if(wr) check(fsync(fd)==0);
    else check(read(fd,buf,1)==0);
    check(!fstat(fd,&st) && st.st_size==(off_t)target);
    check(close(fd)==0);
    if(wr){
        uint64_t ns=now()-begin;
        ticks();
        printf("INTEGRITY_NS %llu\n",(unsigned long long)ns);
    }
    printf("PROBE %s %u OK\n",argv[1],target);
    return 0;
}
