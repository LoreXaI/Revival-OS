/* Separate resident companion. Touch by pread, count with mincore without
 * faulting it back in. No permanent mapping or pin on the test file. */
static int hot_fd;
static void heat(int create)
{
    hot_fd=open("/tmp/data/hot",create?O_CREAT|O_EXCL|O_WRONLY:O_RDONLY,0600);
    OK(hot_fd>=0);
    for (unsigned n=0;n<(create?1:3);n++)
        for(unsigned i=0;i<8*M;i+=sizeof(buf)){
            fill(i);
            if(create) OK(pwrite(hot_fd,ref,sizeof(buf),i)==sizeof(buf));
            else chunk(hot_fd,i,sizeof(buf));
        }
    if(create) OK(!fsync(hot_fd));
    OK(!close(hot_fd));
}
static void hot(unsigned kib)
{
    unsigned char vec[2048];
    hot_fd=open("/tmp/data/hot",O_RDONLY);
    OK(hot_fd>=0);
    void *p=mmap(NULL,8*M,PROT_READ,MAP_PRIVATE,hot_fd,0);
    OK(p!=MAP_FAILED && !mincore(p,8*M,vec));
    unsigned resident=0;
    for(unsigned i=0;i<sizeof(vec);i++) resident+=vec[i]&1;
    printf("HOT %u %u\n",kib,resident);
    OK(!munmap(p,8*M) && !close(hot_fd));
}
