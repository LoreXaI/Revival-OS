/* Two different files. One long description per file, plus a reopened reader.
 * Use real resident pages after the last requested block as the observable. */
static unsigned beyond(int f, unsigned end)
{
    unsigned char v[256];
    void *p=mmap(NULL,M,PROT_READ,MAP_PRIVATE,f,end);
    OK(p!=MAP_FAILED && !mincore(p,M,v));
    OK(!munmap(p,M));
    unsigned i=0;
    while(i<sizeof(v) && (v[i]&1)) i++;
    return i;
}
static void automatic(void)
{
    const char *names[]={PATH,"/tmp/data/second"};
    int f[2];
    OK(access(DEVICE,F_OK)==-1 && errno==ENOENT);
    for(unsigned i=0;i<2;i++) {
        f[i]=open(names[i],O_RDONLY);
        OK(f[i]>=0);
    }
    for(unsigned pos=0;pos<24*M+2*sizeof(buf);pos+=sizeof(buf))
        for(unsigned i=0;i<2;i++) chunk(f[i],BEGIN+pos,sizeof(buf));
    for(unsigned i=0;i<2;i++){
        unsigned end=BEGIN+24*M+2*sizeof(buf);
        unsigned maximum=0;
        for(unsigned j=0;j<4;j++) {
            unsigned n=beyond(f[i],end);
            printf("TAIL %u %u %u\n",i,j,n);
            if(n>maximum) maximum=n;
            chunk(f[i],end,sizeof(buf));
            end+=sizeof(buf);
        }
        printf("AUTOMATIC %u %u\n",i,maximum);
        OK(maximum==128 && !close(f[i]));
        int other=open(names[i],O_RDONLY);
        OK(other>=0);
        chunk(other,BEGIN+32*M,sizeof(buf));
        OK(beyond(other,BEGIN+32*M+sizeof(buf))<=64 && !close(other));
    }
    puts("PASS-AUTO two files reopen no controller");
    puts("PASS-CONTENT");
}
