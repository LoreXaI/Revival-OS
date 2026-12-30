if(!strcmp(argv[1],"stop16")){
    OK(cmd(1,fd)==8 && cmd(3,fd)==-1 && errno==EBUSY); state(1);
    OK(cmd(0,0)==8); state(0);
    OK(cmd(3,fd)==8);
    scan(fd,0,16*M); state(3);
    OK(status[2] && !status[3] && !status[4]);
    resident(fd,16*M);
    OK(cmd(0,0)==8); state(0);
}else if(!strcmp(argv[1],"jump")){
    OK(cmd(3,fd)==8);
    scan(fd,0,10*M); scan(fd,12*M,10*M);
    int f=open(PATH,O_RDONLY); OK(f>=0);
    scan(f,22*M,4*M); state(3);
    OK(status[2] && !status[3] && status[7] && !close(f));
    OK(cmd(0,0)==8); state(0);
}else if(!strcmp(argv[1],"eof")){
    OK(cmd(3,fd)==8);
    scan(fd,0,16*M); state(3); OK(!status[3]);
    unsigned prev=0,last=0;
    for(unsigned page=4096;page<10240;page+=16){
        scan(fd,page*4096,16*4096); state_silent(3);
        if(status[3]==prev) continue;
        OK(status[3]==prev+1 && page<=10240-160);
        printf("GRANT number=%u consumed_page=%u\n",status[3],page);
        if(prev) OK(page-last==128);
        else OK(status[4]>=4096 && status[4]>=page && status[4]<page+16);
        last=page; prev=status[3];
    }
    OK(pread(fd,buf,1,40*M)==0); state(3);
    OK(prev && last+128>10240-160 && status[3]==prev);
    OK(cmd(0,0)==8); state(0);
}else if(!strcmp(argv[1],"return") || !strcmp(argv[1],"nfs")){
    int nfs=!strcmp(argv[1],"nfs");
    int f=nfs?open("/tmp/nfs-read/big",O_RDONLY):fd; OK(f>=0);
    OK(cmd(3,fd)==8);
    scan(f,0,16*M); state(3); resident(fd,16*M);
    scan(f,16*M,20*M); state(3);
    OK(status[3] && status[4]>=4096);
    resident(fd,36*M);
    OK(cmd(0,0)==8); state(0);
    unsigned frozen=status[3];
    scan(f,36*M,2*M); state(0);
    unsigned tail=resident(fd,38*M);
    if(!nfs) OK(tail<=64);
    scan(f,38*M,2*M); OK(pread(f,buf,1,40*M)==0);
    state(0); OK(status[3]==frozen);
    if(nfs) OK(!close(f));
    OK(!close(ctl));
    ctl=open(DEVICE,O_RDWR); OK(ctl>=0); state(0);
    OK(cmd(3,fd)==8); state(3); OK(!status[2] && !status[3]);
    OK(cmd(0,0)==8); state(0);
}
