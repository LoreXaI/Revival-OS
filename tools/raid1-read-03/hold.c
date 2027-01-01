/* Private laboratory controller. The outer custodian supplies an attested
 * O_RDONLY fd 3, stdin pipe and a finite trial. No path or device argument. */
#define _FILE_OFFSET_BITS 64
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static int ctl;
static int command(uint32_t value, uint32_t file)
{
    uint32_t data[2] = {value, file};
    return write(ctl,data,sizeof(data)) == sizeof(data);
}
static int show(unsigned mode)
{
    uint32_t words[20];
    if(read(ctl,words,sizeof(words))!=sizeof(words) || words[0]!=3 || words[1]!=mode)
        return 0;
    fputs("RA3",stdout);
    for(unsigned i=0;i<20;i++) printf(" %u",words[i]);
    return putchar('\n')!=EOF && !fflush(stdout) && (!mode || !words[6]);
}
static int control(void)
{
    return open("/proc/revival_ra",O_RDWR|O_CLOEXEC|O_NOFOLLOW);
}
int main(int argc,char **argv)
{
    struct stat s;
    char c;
    int success=0;
    if(argc!=2 || strlen(argv[1])!=1 || !strchr("0134",argv[1][0]) ||
       fstat(3,&s) || !S_ISREG(s.st_mode) || (fcntl(3,F_GETFL)&O_ACCMODE)!=O_RDONLY)
        return 2;
    unsigned mode=argv[1][0]-'0';
    sigset_t allow;
    sigemptyset(&allow);
    sigaddset(&allow,SIGALRM);
    if(signal(SIGALRM,SIG_DFL)==SIG_ERR || sigprocmask(SIG_UNBLOCK,&allow,NULL))
        return 2;
    alarm(120);
    ctl=control();
    if(ctl<0 || !show(0)) return 3;
    if((!mode || command(mode,3)) && show(mode)){
        while(read(0,&c,1)==1){
            if(c=='Q'){ success=1; break; }
            if(c!='?'){
                uint32_t cap=c=='1'?128:c=='2'?256:c=='5'?512:0;
                if(mode!=4 || !cap || !command(cap,0)) break;
            }
            if(!show(mode)) break;
        }
    }
    if(!command(0,0) || !show(0) || close(ctl)) return 4;
    ctl=control();
    if(ctl<0 || !show(0) || close(ctl)) return 5;
    return success ? 0 : 6;
}
