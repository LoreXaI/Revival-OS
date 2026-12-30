if(!strcmp(argv[1],"capnfs")){
    int f=open("/tmp/nfs-read/big",O_RDONLY); OK(f>=0);
    /* Use separate files for NFSD's local mapping and client-side cache. */
    OK(!posix_fadvise(f,0,0,POSIX_FADV_RANDOM));
    const unsigned modes[]={0,128,256,2,0};
    for(unsigned i=0;i<5;i++){
        unsigned mode=modes[i];
        OK(cmd(mode,mode?fd:0)==8);
        scan(f,8*i*M,8*M);
        state(mode);
        unsigned ahead=i==4?0:resident(fd,8*(i+1)*M);
        printf("NFSD stage=%u mode=%u end_mib=%u pages=%u\n",i,mode,8*(i+1),ahead);
    }
    OK(!close(f));
}
