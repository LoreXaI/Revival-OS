/* Private RAM variant, assembled from the versioned OPT-04 SAT16 implementation.
 * Retain only the topology and power helpers after section garbage collection. */
#define main health_main
#define HEALTH_PASSIVE
#include "health.c"
#undef main

static bool held(int fd,const char *path)
{
    struct stat s,h;
    return !lstat(path,&s) && S_ISREG(s.st_mode) && s.st_uid==0 && s.st_nlink==1 &&
        !fstat(fd,&h) && h.st_dev==s.st_dev && h.st_ino==s.st_ino;
}
int main(int argc,char **argv)
{
    if (argc!=4 || geteuid() || (!SAME(argv[1],"0") && !SAME(argv[1],"1")) ||
        !held(8,RUN "/sample.lock") || !held(9,LOCK9) || !absent(RUN "/stopping"))
        return 2;
    umask(077);
    int role=argv[1][0]-'0';
    struct disk d={0};
    if (!raid() || !member(role,&d) || !*d.wwid || !SAME(d.name,argv[2]) ||
        !SAME(d.seq,argv[3]) || signal(SIGTERM,interrupt)==SIG_ERR ||
        signal(SIGINT,interrupt)==SIG_ERR || signal(SIGHUP,interrupt)==SIG_ERR)
        return 2;
    char *result=health_passive(&d);
    if (stopped || !unchanged(&d) || !absent(RUN "/stopping")) return 2;
    return SAME(result,"spinning") ? 0 : SAME(result,"standby") ? 90 : 91;
}
