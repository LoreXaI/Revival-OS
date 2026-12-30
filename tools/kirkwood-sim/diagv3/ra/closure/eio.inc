if(!strcmp(argv[1],"eio")){
    /* Disposable synthetic members only. No injected controller abort. */
    struct { struct fiemap map; struct fiemap_extent page; } x={0};
    x.map.fm_start=8*M;
    x.map.fm_length=4096;
    x.map.fm_flags=FIEMAP_FLAG_SYNC;
    x.map.fm_extent_count=1;
    OK(!ioctl(fd,FS_IOC_FIEMAP,&x.map) && x.map.fm_mapped_extents==1);
    OK(x.page.fe_logical<=8*M && x.page.fe_logical+x.page.fe_length>=8*M+4096);
    OK(!(x.page.fe_flags & ~FIEMAP_EXTENT_LAST));
    unsigned long long phys=x.page.fe_physical+8*M-x.page.fe_logical;
    OK(!(phys%4096) && phys+4096<=64*M);
    char spec[64]; int len=snprintf(spec,sizeof(spec),"%llu 8\n",phys/512);
    for(char m='b';m<='c';m++){
        char dest[128];
        snprintf(dest,sizeof(dest),"/sys/block/md0/md/dev-sd%c3/bad_blocks",m);
        int bad=open(dest,O_WRONLY); OK(bad>=0 && write(bad,spec,len)==len && !close(bad));
        char check[64]={0}; bad=open(dest,O_RDONLY);
        OK(bad>=0 && read(bad,check,63)>0 && !strcmp(check,spec) && !close(bad));
    }
    OK(cmd(1,fd)==8);
    OK(pread(fd,buf,4096,8*M)==-1 && errno==EIO);
    state(1);
    scan(fd,12*M,20*M); state(1);
    OK(!status[3]);
    unsigned before=resident(fd,32*M);
    OK(!posix_fadvise(fd,12*M,0,POSIX_FADV_DONTNEED));
    OK(!posix_fadvise(fd,0,0,POSIX_FADV_NORMAL));
    scan(fd,12*M,20*M); state(1); OK(status[3]);
    printf("EIO acknowledged=2 errno=%d sector=%llu before_pages=%u reset_grants=%u\n",EIO,phys/512,before,status[3]);
    OK(cmd(0,0)==8); state(0);
}
