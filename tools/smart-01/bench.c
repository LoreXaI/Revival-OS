/* VersatilePB only. Substituted topology, regular target, synthetic SAT. */
#define main mock_entry
#include "mock.c"
#undef main
int d0(void);
int main(int argc,char **argv)
{
    char line[1024]; FILE *cmd=fopen("/proc/cmdline","r");
    assert(cmd && fgets(line,sizeof(line),cmd) && strstr(line,"opt01.synthetic=1"));
    fclose(cmd);
    if (argc==1) { assert(!d0()); return mock_entry(argc,argv); }
    assert(argc==2);
    if (SAME(argv[1],"d0")) {
        return d0();
    }
    assert(SAME(argv[1],"active") || SAME(argv[1],"standby"));
    obs=mmap(NULL,sizeof(*obs),PROT_READ|PROT_WRITE,MAP_SHARED|MAP_ANONYMOUS,-1,0);
    assert(obs!=MAP_FAILED);
    int active=SAME(argv[1],"active");
    verify(active?SPIN:NORMAL,active?"spinning":"standby",1,1);
    return active?0:90;
}
