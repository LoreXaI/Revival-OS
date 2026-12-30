if(!strcmp(argv[1],"conflict")){
    OK(cmd(1,fd)==8);
    scan(fd,0,18*M); state(1);
    unsigned grants=status[3]; OK(grants);
    int ra=open("/sys/block/md0/queue/read_ahead_kb",O_WRONLY);
    OK(ra>=0 && write(ra,"256",3)==3 && !close(ra));
    scan(fd,18*M,3*M);
    OK(read(ctl,status,32)==32 && status[6]==1 && status[3]==grants);
    ra=open("/sys/block/md0/queue/read_ahead_kb",O_WRONLY);
    OK(ra>=0 && write(ra,"128",3)==3 && !close(ra));
    scan(fd,21*M,3*M);
    OK(read(ctl,status,32)==32 && status[6]==1 && status[3]==grants);
    printf("CONFLICT latched=1 frozen=%u\n",grants);
    OK(cmd(0,0)==8 && cmd(1,fd)==8); state(1);
    OK(!status[3] && !status[2]);
} else if(!strcmp(argv[1],"advice")){
    OK(cmd(1,fd)==8);
    OK(!posix_fadvise(fd,0,0,POSIX_FADV_SEQUENTIAL));
    scan(fd,0,18*M); state(1); OK(!status[3]);
    OK(!posix_fadvise(fd,0,0,POSIX_FADV_RANDOM));
    scan(fd,18*M,2*M); state(1); OK(!status[3]);
    OK(!posix_fadvise(fd,0,0,POSIX_FADV_NORMAL));
    OK(!posix_fadvise(fd,20*M,M,POSIX_FADV_WILLNEED));
    scan(fd,20*M,20*M); state(1);
    OK(pread(fd,buf,1,40*M)==0);
    printf("ADVICE sequential_mib=18 random_mib=2 normal_mib=20 willneed_mib=1 grants=%u\n",status[3]);
} else if(!strcmp(argv[1],"concurrent")){
    int p[2],q[2]; char c='x'; OK(!pipe(p) && !pipe(q));
    OK(cmd(1,fd)==8);
    scan(fd,0,2*M);
    int pid=fork(); OK(pid>=0);
    if(!pid){
        OK(!close(ctl) && !close(fd) && !close(p[1]) && !close(q[0]));
        int second=open(PATH,O_RDONLY); OK(second>=0);
        for(unsigned j=0;j<18;j++){
            OK(read(p[0],&c,1)==1);
            scan(second,(22+j)*M,M);
            OK(write(q[1],&c,1)==1);
        }
        OK(!close(second)); _exit(0);
    }
    OK(!close(p[0]) && !close(q[1]));
    for(unsigned j=0;j<18;j++){
        OK(write(p[1],&c,1)==1);
        scan(fd,(2+j)*M,M);
        OK(read(q[0],&c,1)==1);
    }
    int st; OK(waitpid(pid,&st,0)==pid && WIFEXITED(st) && !WEXITSTATUS(st));
    state(1); OK(status[7] && status[3]);
    printf("DUAL first_mib=20 second_mib=18 rounds=18 other=%u grants=%u\n",status[7],status[3]);
} else if(!strcmp(argv[1],"pressure")){
    OK(cmd(1,fd)==8);
    scan(fd,0,16*M); state(1);
    unsigned bytes=76*M;
    volatile unsigned char *mem=mmap(NULL,bytes,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
    OK(mem!=MAP_FAILED);
    for(unsigned i=0;i<bytes;i+=4096) mem[i]=(i>>12)^0x5a;
    scan(fd,16*M,24*M); state(1);
    for(unsigned i=0;i<bytes;i+=4096) OK(mem[i]==(unsigned char)((i>>12)^0x5a));
    FILE *f=fopen("/proc/meminfo","r"); char line[128]; unsigned avail=0;
    OK(f);
    while(fgets(line,sizeof(line),f)) if(sscanf(line,"MemAvailable: %u",&avail)==1) break;
    OK(!fclose(f) && avail && !munmap((void*)mem,bytes));
    printf("PRESSURE anon_mib=76 avail_kib=%u grants=%u\n",avail,status[3]);
} else if(!strcmp(argv[1],"interrupt")){
    OK(!close(ctl));
    int pid=fork(); OK(pid>=0);
    if(!pid){
        ctl=open(DEVICE,O_RDWR); OK(ctl>=0 && cmd(1,fd)==8);
        scan(fd,0,20*M); state(1); OK(status[3]);
        kill(getpid(),SIGKILL); _exit(1);
    }
    int st; OK(waitpid(pid,&st,0)==pid && WIFSIGNALED(st) && WTERMSIG(st)==SIGKILL);
    ctl=open(DEVICE,O_RDWR); OK(ctl>=0); state(0);
    scan(fd,20*M,4*M); OK(resident(fd,24*M)<=64);
    OK(cmd(1,fd)==8); scan(fd,24*M,4*M); state(1); OK(!status[3]);
    printf("INTERRUPT sigkill=1 ref_mib=4 rearm_mib=4\n");
}
