/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Independent HTTP/1.1 stream with a fixed resource in the isolated QK pair. */
#define GETS 24
struct timing {
    uint64_t start[GETS],done[GETS];
};
static int extra(int tx, unsigned port) {
    int sock=socket(AF_INET,SOCK_STREAM,0);
    CHECK(sock>=0);
    struct sockaddr_in local=addr(1,port+1000);
    if(tx) CHECK(!connect(sock,(struct sockaddr *)&local,sizeof local));
    else CHECK(!bind(sock,(struct sockaddr *)&local,sizeof local) && !listen(sock,1));
    return sock;
}
static void interact(int sock,int tx,int trigger,struct timing *r){
    const char get[]="GET /status HTTP/1.1\r\nHost: fixture.invalid\r\n\r\n";
    const char header[]="HTTP/1.1 200 OK\r\nContent-Type: application/octet-stream\r\nContent-Length: 1024\r\n\r\n";
    unsigned char response[sizeof header-1+1024],msg[sizeof response];
    memcpy(response,header,sizeof header-1);
    uint64_t t0=0;
    if(!tx) CHECK(read(trigger,&t0,sizeof t0)==sizeof t0);
    for(unsigned i=0;i<GETS;i++){
        memset(response+sizeof header-1,i,1024);
        if(tx){
            CHECK(recv(sock,msg,sizeof get-1,MSG_WAITALL)==sizeof get-1 && !memcmp(msg,get,sizeof get-1));
            CHECK(send(sock,response,sizeof response,MSG_NOSIGNAL)==sizeof response);
        }else{
            uint64_t due=t0+(i+1)*10000000ULL;
            struct timespec date={due/1000000000,due%1000000000};
            if(ns()<due) CHECK(!clock_nanosleep(CLOCK_MONOTONIC,TIMER_ABSTIME,&date,NULL));
            r->start[i]=ns()-t0;
            CHECK(send(sock,get,sizeof get-1,MSG_NOSIGNAL)==sizeof get-1);
            CHECK(recv(sock,msg,sizeof response,MSG_WAITALL)==sizeof response && !memcmp(msg,response,sizeof response));
            r->done[i]=ns()-t0;
        }
    }
    _exit(0);
}
