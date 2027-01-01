static void pace(int f,unsigned limit)
{
    OK(!setsockopt(f,SOL_SOCKET,SO_MAX_PACING_RATE,&limit,sizeof limit));
}
static void state(int f,const char *id,int phase)
{
    struct tcp_info v={0}; socklen_t len=sizeof v;
    OK(!getsockopt(f,IPPROTO_TCP,TCP_INFO,&v,&len));
    unsigned rate=0;len=sizeof rate;
    OK(!getsockopt(f,SOL_SOCKET,SO_MAX_PACING_RATE,&rate,&len));
    printf("PACE %s %d %u %llu %u %u %u %u %llu %llu %llu\n",id,phase,
           rate,v.tcpi_pacing_rate,v.tcpi_snd_cwnd,v.tcpi_rtt,v.tcpi_total_retrans,
           v.tcpi_data_segs_out,v.tcpi_rwnd_limited,v.tcpi_busy_time,v.tcpi_sndbuf_limited);
}
static void tx(const char *id,int pid,int n,int duo)
{
    int active=*id=='A',listen_cap=*id=='L',apply=*id=='T',port=active?4227:4226;
    unsigned limit=(*id=='R'||*id=='I')?0:atoi(id+1)*1048576u;
    int l=active?-1:listener(port,0);
    if(listen_cap) pace(l,limit);
    pattern(89,n);
    struct timespec res; OK(!clock_getres(CLOCK_MONOTONIC,&res));
    printf("RES %ld\n",res.tv_nsec); fflush(stdout);
    int ctl[2];OK(!pipe(ctl));
    int bulk=fork(); OK(bulk>=0);
    if(!bulk){
        close(ctl[0]);
        if(l>=0)close(l);
        peer(pid);
        int f;
        if(active){
            struct sockaddr_in a=addr(port);
            a.sin_addr.s_addr=inet_addr("198.18.0.2");
            int s=socket(AF_INET,SOCK_STREAM,0);OK(s>=0);
            OK(!bind(s,(void*)&a,sizeof a)); OK(!listen(s,1));
            OK(write(ctl[1],"!",1)==1);
            f=accept(s,NULL,NULL);OK(f>=0);close(s);
        }else f=connect_peer(port);
        for(int p=0;p<3;p++){
            int blocks=p==1?n:16;
            unsigned times[MAX];
            unsigned long long last=us(),now,begin=last;
            for(int i=0;i<blocks;i++){
                OK(recv(f,data[i],STEP,MSG_WAITALL)==STEP);
                now=us();times[i]=now-last;last=now;
            }
            OK(!memcmp(expected,data,blocks*STEP));
            printf("SPAN %d %llu %llu\n",p,begin,last);
            report(id,p,times,blocks,0);fflush(stdout);
            OK(write(f,"K",1)==1);
        }
        close(f);exit(0);
    }
    close(ctl[1]);
    int f;char c;
    if(active){
        OK(read(ctl[0],&c,1)==1);
        f=socket(AF_INET,SOCK_STREAM,0); OK(f>=0);
        struct sockaddr_in a=addr(port);OK(!bind(f,(void*)&a,sizeof a));
        if(limit)pace(f,limit);
        a.sin_addr.s_addr=inet_addr("198.18.0.2");
        OK(!connect(f,(void*)&a,sizeof a));
    }else{
        f=accept(l,NULL,NULL); OK(f>=0); close(l);
    }
    state(f,id,-1);
    for(int p=0;p<3;p++){
        int blocks=p==1?n:16,aux=0,echo=0;
        if(apply && p==1)pace(f,limit);
        if(limit && p==2)pace(f,~0u);
        state(f,id,10+p); fflush(stdout);
        if(p==1 && duo){
            int s=listener(4225,0);
            aux=fork();OK(aux>=0);
            if(!aux){
                close(s);close(f);peer(pid);
                int a=connect_peer(4225);
                unsigned spans[160]; char ch;
                unsigned long long start=us(),begin=start;
                for(int j=0;j<160;j++){
                    OK(write(a,"x",1)==1); OK(read(a,&ch,1)==1 && ch=='x');
                    unsigned long long now=us();spans[j]=now-start;start=now;
                }
                printf("SPAN 3 %llu %llu\n",begin,start);
                report(id,3,spans,160,0);close(a);exit(0);
            }
            echo=fork();OK(echo>=0);
            if(!echo){
                close(f);int a=accept(s,NULL,NULL);OK(a>=0);char ch;
                for(int j=0;j<160;j++){OK(read(a,&ch,1)==1 && ch=='x');OK(write(a,"x",1)==1);}
                close(a);exit(0);
            }
            close(s);
        }
        unsigned long long start=us();
        for(int i=0;i<blocks;i++) OK(send(f,expected[i],STEP,0)==STEP);
        OK(read(f,&c,1)==1 && c=='K');
        unsigned long long end=us();
        if(aux){done(aux);done(echo);}
        printf("TXSPAN %d %llu %llu %llu\n",p,start,end,us());
        state(f,id,p);
    }
    close(f);close(ctl[0]);done(bulk);
}
