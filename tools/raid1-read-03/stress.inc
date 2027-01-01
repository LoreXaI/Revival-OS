/* Included only by the synthetic stress suite. Mirrors DIAG v3/ra/closure. */
#include <linux/fiemap.h>
#include <linux/fs.h>
#include <sys/ioctl.h>
static void stress(void)
{
    OK(cmd(4,fd)==8);
    span(0,22);
    OK(status[14] && !status[3]);
    OK(cmd(0,0)==8);
    puts("PASS-MD");
}
static void pressure(void)
{
    unsigned bytes=190*M;
    volatile unsigned char *mem=mmap(NULL,bytes,PROT_READ|PROT_WRITE,
                                    MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
    OK(mem!=MAP_FAILED);
    for(unsigned i=0;i<bytes;i+=4096) mem[i]=(i>>12)^0x5a;
    OK(cmd(4,fd)==8);
    span(0,72);
    for(unsigned i=0;i<bytes;i+=4096) OK(mem[i]==(unsigned char)((i>>12)^0x5a));
    OK(!munmap((void*)mem,bytes));
    unsigned g=status[3];
    span(72,96);
    OK(status[3]>g && cmd(0,0)==8);
    printf("PASS-PRESSURE anon_mib=190 veto=%u\n",status[12]);
}
static void fault(void)
{
    struct { struct fiemap map; struct fiemap_extent page; } x={0};
    unsigned at=BEGIN+8*M;
    x.map.fm_start=at;
    x.map.fm_length=4096;
    x.map.fm_flags=FIEMAP_FLAG_SYNC;
    x.map.fm_extent_count=1;
    OK(!ioctl(fd,FS_IOC_FIEMAP,&x.map) && x.map.fm_mapped_extents==1);
    OK(x.page.fe_logical<=at && x.page.fe_logical+x.page.fe_length>=at+4096);
    OK(!(x.page.fe_flags & ~FIEMAP_EXTENT_LAST));
    unsigned long long phys=x.page.fe_physical+at-x.page.fe_logical;
    OK(!(phys%4096) && phys+4096<=6143ULL*M);
    char spec[64];
    int len=snprintf(spec,sizeof(spec),"%llu 8\n",phys/512);
    for(char m='b';m<='c';m++){
        char dest[128];
        snprintf(dest,sizeof(dest),"/sys/block/md0/md/dev-sd%c3/bad_blocks",m);
        int bad=open(dest,O_WRONLY);
        OK(bad>=0 && write(bad,spec,len)==len && !close(bad));
        char check[64]={0};
        bad=open(dest,O_RDONLY);
        OK(bad>=0 && read(bad,check,63)>0 && !strcmp(check,spec) && !close(bad));
    }
    OK(cmd(4,fd)==8);
    OK(pread(fd,buf,4096,at)==-1 && errno==EIO);
    span(12,36);
    OK(!status[3] && status[2]);
    /* Only after proving abstention for 24 MiB. */
    OK(!posix_fadvise(fd,0,0,POSIX_FADV_NORMAL));
    span(48,72);
    OK(status[3] && cmd(0,0)==8);
    puts("PASS-EIO");
}
