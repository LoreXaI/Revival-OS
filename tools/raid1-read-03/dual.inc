/* Two real processes, two distinct opens, disjoint offsets on one inode. */
static void pair(int writing,unsigned start)
{
    int p[2],q[2],rc;
    char c='x';
    OK(!pipe(p) && !pipe(q));
    span(start,start+22);
    unsigned g=status[3], b=status[13];
    OK(g);
    int pid=fork();
    OK(pid>=0);
    if(!pid){
        OK(!close(fd) && !close(ctl) && !close(p[1]) && !close(q[0]));
        int other=open(PATH,writing?O_WRONLY:O_RDONLY);
        OK(other>=0 && write(q[1],&c,1)==1);
        for(unsigned j=0;j<20;j++){
            OK(read(p[0],&c,1)==1);
            for(unsigned k=0;k<M;k+=sizeof(buf)){
                unsigned pos=BEGIN+(180+start+j)*M+k;
                if(writing){
                    fill(pos);
                    OK(pwrite(other,ref,sizeof(ref),pos)==sizeof(ref));
                }else chunk(other,pos,sizeof(buf));
            }
            OK(write(q[1],&c,1)==1);
        }
        if(writing) OK(!fsync(other));
        OK(!close(other));
        _exit(0);
    }
    OK(!close(p[0]) && !close(q[1]) && read(q[0],&c,1)==1);
    for(unsigned j=0;j<20;j++){
        OK(write(p[1],&c,1)==1);
        for(unsigned k=0;k<M;k+=sizeof(buf))
            chunk(fd,BEGIN+(start+22+j)*M+k,sizeof(buf));
        OK(read(q[0],&c,1)==1);
    }
    OK(waitpid(pid,&rc,0)==pid && WIFEXITED(rc) && !WEXITSTATUS(rc));
    OK(!close(p[1]) && !close(q[0]));
    state(4,(start+42)*1024);
    OK(status[13]>b && status[3]<=g+2);
    if(!writing) OK(status[7]);
    sleep(2);
    span(start+42,start+64);
    OK(status[3]>g+2);
}
static void bdi(const char *kb)
{
    int f=open("/sys/block/md0/queue/read_ahead_kb",O_WRONLY);
    OK(f>=0 && write(f,kb,3)==3 && !close(f));
}
static void dual(void)
{
    OK(cmd(4,fd)==8);
    pair(0,0);
    pair(1,64);
    unsigned g=status[3];
    bdi("256");
    span(128,132);
    OK(status[6] && status[3]==g);
    bdi("128");
    span(132,152);
    OK(status[6] && status[3]==g);
    OK(cmd(0,0)==8);
    state(0,0);
    for(unsigned i=244*M;i<264*M;i+=sizeof(buf))
        chunk(fd,BEGIN+i,sizeof(buf));
    OK(!close(fd) && !close(ctl));
    puts("PASS-DUAL readers writer BDI");
    puts("PASS-CONTENT");
}
