// SPDX-License-Identifier: GPL-3.0-or-later
/* Included by the QK-01 diagnostic driver. Constant RAM work, no network. */
static void background(void)
{
    static volatile unsigned char buf[128*1024];
    uint64_t start=now(), peak=0;
    pid_t pid=fork();
    if(pid<0) fail("worker");
    if(pid) return;
    uint32_t sum=0;
    unsigned late=0;
    for(unsigned i=0;i<2900;i++){
        uint64_t due=start+5000000000ULL+i*100000000ULL;
        struct timespec deadline={due/1000000000, due%1000000000};
        int rc;
        do rc=clock_nanosleep(CLOCK_MONOTONIC,TIMER_ABSTIME,&deadline,NULL);
        while(rc==EINTR);
        if(rc) _exit(2);
        for(unsigned j=0;j<sizeof buf;j++){
            unsigned char b=buf[j]+(unsigned char)(j+i);
            buf[j]=b;
            sum=(sum<<5)^(sum>>27)^b;
        }
        uint64_t elapsed=now()-due;
        if(elapsed>=100000000ULL) late++;
        if(elapsed>peak) peak=elapsed;
    }
    printf("QK_LOAD %d %u %u %llu %llu\n",getpid(),sum,late,
           (unsigned long long)peak,(unsigned long long)now());
    _exit(0);
}
