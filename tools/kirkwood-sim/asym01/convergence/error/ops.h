static int op(const char *arg)
{
    check(!access("/mnt/guest.sh",R_OK));
    if(!strcmp(arg,"fill")) {
        int f=open("filler",O_WRONLY|O_CREAT|O_EXCL,0600);
        check(f>=0);
        for(unsigned j=0;j<4095-32;j++) check(write(f,buf,4096)==4096);
        check(close(f)==0);
        return 0;
    }
    if(!strcmp(arg,"gate")) {
        int f=open("in",O_WRONLY);
        check(f<0 && (errno==EACCES||errno==EPERM));
        f=open("missing",O_WRONLY|O_CREAT|O_EXCL,0600);
        check(f<0 && (errno==EACCES||errno==EPERM));
        puts("GATE OK");
        return 0;
    }
    if(!strncmp(arg,"snap",4)) {
        struct stat st;
        int f=open("out",O_RDONLY);
        check(f>=0 && fstat(f,&st)==0);
        ssize_t got=read(f,buf,sizeof(buf));
        check(got>=0 && got==st.st_size && close(f)==0);
        int bad=0;
        if(!strcmp(arg,"snapP")){
            check(got==131072);
            for(ssize_t i=0;i<got;i++) bad+=buf[i]!=0x39;
        }else if(!strcmp(arg,"snapW")||!strcmp(arg,"snapZ")){
            for(ssize_t i=1;i<got;i++) bad+=buf[i]!=0x71;
        }
        printf("SNAP %s %llu %ld %lld %d %d %d\n",arg+4,
            (unsigned long long)st.st_ino,(long)got,(long long)st.st_blocks,
            got?buf[0]:-1,got>1?buf[1]:-1,bad);
        if(!strcmp(arg,"snapP")) check(!bad);
        return 0;
    }
    int reset=!strcmp(arg,"reset"), odd=!strcmp(arg,"odd");
    int success=!strcmp(arg,"ok"), full=!strcmp(arg,"fail")||!strcmp(arg,"fs");
    check(reset||odd||success||full);
    memset(buf,odd?0x71:0x39,sizeof(buf));
    int f=open("out",O_WRONLY|(reset?O_TRUNC:O_SYNC));
    check(f>=0);
    errno=0;
    long w=reset?0:odd?pwrite(f,buf,65539,1):write(f,buf,success?131072:262144);
    int ew=w<0?errno:0,ew2=0,ef=0;
    long w2=-2;
    if(full && w>0) {
        w2=write(f,buf,4096);
        ew2=w2<0?errno:0;
    }
    int fs=(reset||odd||!strcmp(arg,"fs"))?fsync(f):-2;
    if(fs==-1) ef=errno;
    int c=close(f),ec=c<0?errno:0;
    printf("OP %s %ld %d %ld %d %d %d %d %d\n",arg,w,ew,w2,ew2,fs,ef,c,ec);
    if(full) check((ew==ENOSPC || (w>0 && w<=131072 && ew2==ENOSPC)));
    else check(c==0 && (success?w==131072:fs==0 && (reset||w==65539)));
    return 0;
}
