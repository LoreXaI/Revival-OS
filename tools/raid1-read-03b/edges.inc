static void edges(void)
{
    OK(cmd(7,fd)==8);
    span(0,22);
    unsigned g=status[3];
    OK(g);
    OK(!posix_fadvise(fd,0,0,POSIX_FADV_RANDOM));
    span(22,25);
    OK(!posix_fadvise(fd,0,0,POSIX_FADV_NORMAL));
    span(25,34);
    OK(g==status[3]);
    span(34,48);
    OK(status[3]>g);
    g=status[3];
    /* Independent jump and a stream of holes. No speculative enlargement. */
    for(unsigned i=60*M;i<104*M;i+=2*sizeof(buf))
        chunk(fd,BEGIN+i,sizeof(buf));
    state(7,104*1024);
    OK(g==status[3]);
    span(112,122);
    OK(g==status[3]);
    span(122,136);
    OK(status[3]>g);
    g=status[3];
    int w=open(PATH,O_WRONLY);
    OK(w>=0 && !ftruncate(w,BEGIN+256*M));
    span(136,140);
    OK(status[3]==g && status[13] && !close(w));
    OK(!posix_fadvise(fd,0,0,POSIX_FADV_RANDOM));
    span(140,160);
    OK(status[3]==g);
    OK(!posix_fadvise(fd,0,0,POSIX_FADV_SEQUENTIAL));
    span(160,180);
    OK(status[3]==g);
    OK(!posix_fadvise(fd,0,0,POSIX_FADV_NOREUSE));
    span(180,202);
    OK(status[3]==g);
    OK(!posix_fadvise(fd,0,0,POSIX_FADV_NORMAL));
    span(226,256);
    OK(status[3]>g && status[8]+160<=((BEGIN+256*M)/4096));
    OK(pread(fd,buf,sizeof(buf),BEGIN+256*M)==0);
    OK(!close(fd) && cmd(0,0)==8 && !close(ctl));
    puts("PASS-EDGE holes jump writer truncate advice EOF");
    puts("PASS-CONTENT");
}
