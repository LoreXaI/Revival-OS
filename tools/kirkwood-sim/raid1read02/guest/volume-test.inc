/* Same guest, same open file for each sequence of three phases. */
static int change_bdi(const char *mode) {
    const char *path="/sys/block/md0/queue/read_ahead_kb";
    const char *sizes[]={"128","1024","256","1024","0","1024"};
    int low=!strcmp(mode,"low"),disabled=!strcmp(mode,"disabled");
    int eio=!strcmp(mode,"eio"),live=!strcmp(mode,"live");
    control(path,disabled?"0":(low||live)?"128":"1024");
    int fd=open_big();
    for(unsigned k=0;k<6;k++){
        control(path,sizes[k]);
        printf("PHASE %u\n",k);
        reset(live?30002:(eio&&(k==2||k==3))?30003:30001);
        unsigned start=(k<4?k*8:80+(k-4)*16)*M;
        unsigned dose=k==4||disabled?M:8*M;
        for(unsigned j=0;j<dose;j+=STEP)
            check_step(fd,start+j);
        usleep(100000);showwatch();snapshot(fd,start+dose);
    }
    require(!close(fd));
    control(path,"128");
    return 0;
}
static int volumes(const char *mode) {
    int pause=!strcmp(mode,"pause");
    if (pause) reset(20000);
    int fd=open_big();
    unsigned base=0;
    if(!strcmp(mode,"explicit")) event(fd,POSIX_FADV_SEQUENTIAL);
    if(!strcmp(mode,"noreuse")) event(fd,POSIX_FADV_NOREUSE);
    if(!strcmp(mode,"random")) event(fd,POSIX_FADV_RANDOM);
    for(int k=0;k<3;k++){
        unsigned control=k==0?10128:k==1?11024:
                !strcmp(mode,"loose")?10128:20128;
        if(pause) control=k==1?11024:20000;
        printf("PHASE %d\n",k);
        reset(control);
        unsigned step=!strcmp(mode,"large")?M:STEP;
        unsigned span=pause?2*M:16*M;
        for(unsigned j=0;j<span;j+=step){
            fill(base+j,step);
            require(pread(fd,buf,step,base+j)==(ssize_t)step && !memcmp(buf,ref,step));
        }
        base+=span;
        usleep(100000);showwatch();snapshot(fd,base);
    }
    require(!close(fd));
    return 0;
}
