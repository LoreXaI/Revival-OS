#include <sys/ioctl.h>
#include <linux/fs.h>
#include <linux/fiemap.h>
#define MIB 1048576LL
static off_t pos[2];
static void layout(const char *file, int actor, int target){
    int f=open(file,O_RDWR);
    OK(f>=0);
    struct info {struct fiemap map;struct fiemap_extent ext[128];} info={0};
    info.map.fm_length=~0ULL;
    info.map.fm_flags=FIEMAP_FLAG_SYNC;
    info.map.fm_extent_count=128;
    OK(ioctl(f,FS_IOC_FIEMAP,&info)==0);
    for(unsigned i=0;i<info.map.fm_mapped_extents;i++){
        struct fiemap_extent *e=&info.ext[i];
        off_t lo=e->fe_physical,hi=lo+e->fe_length;
        off_t dest=target<0?lo:target*MIB;
        if(dest>=lo && dest+8*MIB<=hi){
            pos[actor]=e->fe_logical+dest-lo;
            printf("MAP %d %lld %lld %lld %lld %u\n",actor,(long long)pos[actor],(long long)dest,(long long)lo,(long long)hi,e->fe_flags);
            close(f);
            return;
        }
    }
    fprintf(stderr,"MAPFAIL %d %d %u\n",actor,target,info.map.fm_mapped_extents);
    exit(4);
}
static void fill(int actor,int verify){
    int f=open("/tmp/data/arena",O_RDWR|O_DIRECT);
    OK(f>=0);
    for(int i=0;i<64;i++){
        off_t off=pos[actor]+i*sizeof(buf);
        if(verify){
            OK(pread(f,buf,sizeof(buf),off)==sizeof(buf));
            for(unsigned j=0;j<sizeof(buf);j++)OK(buf[j]==(unsigned char)(j*31+(j>>8)+i));
        }else{
            for(unsigned j=0;j<sizeof(buf);j++)buf[j]=(unsigned char)(j*31+(j>>8)+i);
            if(INVERT && actor && kind>=3)for(unsigned j=0;j<sizeof(buf);j++)buf[j]^=255;
            OK(pwrite(f,buf,sizeof(buf),off)==sizeof(buf));
        }
    }
    OK(!fsync(f) && !close(f));
}
