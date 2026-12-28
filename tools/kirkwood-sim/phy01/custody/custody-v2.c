/* SPDX-License-Identifier: GPL-2.0 */
/* PHY-01 lab harness. Runs an external, separately qualified admission
 * adapter. Does not write any MD attribute. No operator credentials. */
#define _GNU_SOURCE
#include <sys/prctl.h>
#include <sys/stat.h>
#include <sys/vfs.h>
#include <sys/wait.h>
#include <linux/magic.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <poll.h>
#include <signal.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#define TOOL "/usr/libexec/revival/storage-maintenance-md"
#define HEART 10000
#define SETTLE 35000
#define STEP 3000
#define SLICE 125
typedef long long ms;
static int journal=-1,logfd=-1,live=1;
static int reader;
static struct stat obs,ctrl,hook_id,tool_id;
static volatile sig_atomic_t caught;
static const char *reason;
static ms lease,deadline;
static void capture(int signo){caught=signo;}
static ms now(void){
    struct timespec t;
    if(clock_gettime(CLOCK_MONOTONIC,&t)) _exit(70);
    return 1000LL*t.tv_sec+t.tv_nsec/1000000;
}
static void stop(const char *why){if(!reason)reason=why;}
static bool event(const char *kind,const char *detail){
    char row[128];
    int n=snprintf(row,sizeof(row),"%s %lld%s%s\n",kind,now(),detail?" ":"",detail?detail:"");
    if(n<=0||n>=(int)sizeof(row)||write(journal,row,n)!=n){
        stop("LOG"); return false;
    }
    if(live && write(1,row,n)!=n){live=0;stop("OUTPUT");}
    return true;
}
static int finish(const char *status,int rc){
    if(!event("FINAL",status)) return 70;
    return rc;
}
static bool identical(const struct stat *a,const struct stat *b){
    return a->st_dev==b->st_dev && a->st_ino==b->st_ino;
}
static bool safe(const char *file,mode_t mask,struct stat *dest){
    return !lstat(file,dest)&&dest->st_uid==0&&dest->st_gid==0&&
        dest->st_nlink==1&&dest->st_mode==mask;
}
static bool pinned(void){
    struct stat s;
    return safe("observation",S_IFREG|0600,&s)&&identical(&obs,&s)&&
      safe("control",S_IFIFO|0600,&s)&&identical(&ctrl,&s)&&
      safe("hook.sh",S_IFREG|0600,&s)&&identical(&hook_id,&s)&&
      !stat(TOOL,&s)&&identical(&tool_id,&s);
}
/* Only a byte on a still-live pipe can grant or extend the lease.
 * A request received after expiry cannot revive it. */
static bool pump(int wait_ms,bool armed){
    struct pollfd f={.fd=0,.events=POLLIN};
    int n=poll(reason?NULL:&f,reason?0:1,wait_ms);
    ms t=now();
    if(caught) stop(caught==SIGHUP?"HUP":"SIGNAL");
    if(t>=deadline) stop("DEADLINE");
    if(t>=lease) stop("EXPIRED");
    if(reason) return false;
    if(n<0){if(errno!=EINTR)stop("CHANNEL");return false;}
    if(!n)return false;
    if(f.revents&(POLLHUP|POLLERR|POLLNVAL)){stop("EOF");return false;}
    char byte[2];
    if(read(0,byte,sizeof(byte))!=1){stop("EOF_OR_FRAME");return false;}
    if(armed && byte[0]=='G')return true;
    if(!armed && byte[0]=='H')lease=t+HEART;
    else stop(byte[0]=='S'?"STOP":"PROTOCOL");
    return false;
}
static void pause_to(ms until,bool mandatory){
    ms remain;
    while((mandatory||!reason)&&(remain=until-now())>0) pump(remain>SLICE?SLICE:remain,false);
}
/* Hooks must be short, synchronous and independently bounded. Never
 * kill a mount-restoration section. Recheck the channel before dispatch. */
static int hook(const char *phase, bool closing){
    pump(0,false);
    if((!closing&&reason)||!pinned())return -1;
    pid_t pid=fork();
    if(pid<0)return -1;
    if(!pid){
        if(dup2(logfd,1)!=1||dup2(logfd,2)!=2||close(0)||open("/dev/null",O_RDONLY)!=0)
            _exit(127);
        execl("/bin/sh","sh","./hook.sh",phase,(char *)0);
        _exit(127);
    }
    ms begin=now();
    int status;
    for(;;){
        pid_t got=waitpid(pid,&status,WNOHANG);
        if(got==pid)break;
        if(got<0&&errno!=EINTR)return -1;
        pump(50,false);
        if(now()-begin>8000)stop("SLOW_HOOK");
    }
    pump(0,false);
    return WIFEXITED(status)?WEXITSTATUS(status):-1;
}
static bool child_of_owner(int pid){
    char path[80],line[512];
    snprintf(path,sizeof(path),"/proc/%d/stat",pid);
    FILE *f=fopen(path,"re");
    if(!f)return false;
    char *tail=fgets(line,sizeof(line),f)?strrchr(line,')'):NULL;
    fclose(f);
    int ppid;
    return tail&&sscanf(tail+1," %*c %d",&ppid)==1&&ppid==getpid();
}
/* The BusyBox timeout watchdog can survive the process it guarded
 * and is then also adopted by this subreaper. Never pick it as owner,
 * whether alive or zombie. Do not steal status from the native observer. */
static void reap_aux(void){
    for(;;){
        siginfo_t info={0};
        if(waitid(P_ALL,0,&info,WEXITED|WNOHANG|WNOWAIT)<0||
           !info.si_pid||info.si_pid==reader)return;
        if(waitpid(info.si_pid,NULL,WNOHANG)!=info.si_pid)return;
    }
}
/* Subreaper adopts the exact native observer after start exits.
 * One enumeration of process IDs before the window, no sampling scan. */
static int find_reader(void){
    DIR *d=opendir("/proc");
    if(!d)return -1;
    int seen=0;
    struct dirent *e;
    while((e=readdir(d))){
        int pid=atoi(e->d_name);
        if(pid<=0||!child_of_owner(pid))continue;
        char path[80];
        struct stat st;
        snprintf(path,sizeof(path),"/proc/%d/exe",pid);
        if(stat(path,&st)||!identical(&tool_id,&st))continue;
        /* Never choose between two candidate native observers. The
         * post-selection witness must also verify both private FDs. */
        if(seen){seen=-1;break;}
        seen=pid;
    }
    closedir(d);
    return seen;
}
/* Returns 2 only after worker_started has closed its inotify descriptor.
 * Never interprets a disappearing or recycled PID as permission to cancel. */
static int witness(void){
    char path[96],target[128];
    struct stat s;
    int status;
    if(reader<=0||waitpid(reader,&status,WNOHANG)!=0||!pinned())return 0;
    snprintf(path,sizeof(path),"/proc/%d/exe",reader);
    if(stat(path,&s))return 1;
    if(!identical(&tool_id,&s))return 0;
    snprintf(path,sizeof(path),"/proc/%d/fd",reader);
    DIR *d=opendir(path);
    if(!d)return 1;
    bool a=false,b=false,inotify=false,ok=true;
    for(;;){
        errno=0;
        struct dirent *e=readdir(d);
        if(!e){if(errno)ok=false;break;}
        if(e->d_name[0]=='.')continue;
        ssize_t n=readlinkat(dirfd(d),e->d_name,target,sizeof(target)-1);
        if(n<0){ok=false;break;}
        target[n]=0;
        if(strstr(target,"inotify"))inotify=true;
        if(fstatat(dirfd(d),e->d_name,&s,0)) {ok=false;break;}
        if(identical(&s,&obs))a=true;
        if(identical(&s,&ctrl))b=true;
    }
    closedir(d);
    if(waitpid(reader,&status,WNOHANG)!=0)return 0;
    if(!child_of_owner(reader))return 1;
    if(!ok||!a||!b)return 1;
    return inotify?1:2;
}
static int run(int seconds){
    struct statfs fs;
    struct stat sd;
    if(setsid()<0||prctl(PR_SET_CHILD_SUBREAPER,1,0,0,0)||
       statfs(".",&fs)||(unsigned long)fs.f_type!=TMPFS_MAGIC||
       stat(".",&sd)||sd.st_mode!=(S_IFDIR|0700)||sd.st_uid||sd.st_gid||
       !safe("hook.sh",S_IFREG|0600,&hook_id)||stat(TOOL,&tool_id)||
       !S_ISREG(tool_id.st_mode)||tool_id.st_uid||(tool_id.st_mode&0022)||
       fcntl(1,F_SETFL,O_NONBLOCK)<0)return 70;
    int flags=O_WRONLY|O_EXCL|O_CREAT|O_CLOEXEC|O_NOFOLLOW;
    journal=open("events",flags,0600);
    if(journal<0)return 70;
    logfd=open("hooks.log",flags,0600);
    if(logfd<0||close(open("observation",flags,0600))||mkfifo("control",0600)||
       !safe("observation",S_IFREG|0600,&obs)||!safe("control",S_IFIFO|0600,&ctrl))
        return finish("no_start",2);
    deadline=lease=now()+HEART;
    event("ARMED",NULL);
    while(!reason&&!pump(SLICE,true)){}
    if(reason){event(reason,NULL);return finish("no_start",2);}
    ms origin=now();
    lease=origin+HEART;
    deadline=origin+1000LL*seconds;
    event("GO",NULL);
    int start_rc=hook("start",false);
    ms settled=now()+SETTLE;
    if(start_rc==0)event("ACK",NULL);
    else stop("START_ERROR");
    reap_aux();
    reader=find_reader();
    if(reader<=0)stop("NO_READER");
    ms next=now();
    bool ready=false;
    while(!reason){
        if(now()>=next){
            reap_aux();
            if(witness()==0){stop("OBSERVER_EXIT");break;}
            bool before=now()<settled;
            if(hook(before?"settling":"owned",false)!=0){stop("GUARD");break;}
            if(!before&&!reason){
                if(witness()!=2){stop("UNCONFIRMED");break;}
                if(!ready){event("READY",NULL);ready=true;}
            }
            next=now()+STEP;
        }
        pump(SLICE,false);
    }
    event(reason,NULL);
    int evidence=witness();
    /* A transient /proc read failure at or after steady state must never
     * make a window valid. Allow two extra seconds only for withdrawal. */
    ms grace=now()+2000;
    while(evidence==1 && (now()<settled || now()<grace)){
        pump(SLICE,false);
        evidence=witness();
    }
    int cancel=-1;
    /* A failed start hook can still have left an adopted, confirmed
     * observer. Ask that owner only, via FIFO under the hook's lock.
     * Even a successful withdrawal cannot erase START_ERROR. */
    if(evidence==2){
        event("CANCEL",NULL);
        cancel=hook("cancel",true);
    }
    bool retired=false;
    if(reader>0){
        int status;
        ms bound=now()+2000;
        for(;;){
            pid_t done=waitpid(reader,&status,WNOHANG);
            if(done==reader){
                retired=WIFEXITED(status)&&WEXITSTATUS(status)==0;
                break;
            }
            if((done<0&&errno!=EINTR)||now()>=bound)break;
            pump(SLICE,false);
        }
    }
    reap_aux();
    int post1=hook("post",true);
    pause_to(now()+2000,true);
    int post2=hook("post",true);
    reap_aux();
    if(post1==20&&post2==20)return finish("foreign_untouched",3);
    if(post1||post2||start_rc||!pinned()||!event("RELEASE",NULL))
        return finish("unverified",4);
    int fd=open("observation",O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
    if(fd<0)return finish("unverified",4);
    char data[32];
    ssize_t n=read(fd,data,sizeof(data));
    close(fd);
    if(n==9&&!memcmp(data,"passed 0\n",9))return finish("completed_verified",0);
    if(retired&&!cancel&&!n)return finish("cancelled_verified",0);
    return finish("unverified",4);
}
int main(int argc,char **argv){
    if(argc!=2||getuid()||geteuid()||isatty(0)||isatty(1))return 70;
    char *end;
    long sec=strtol(argv[1],&end,10);
    if(*end||sec<60||sec>240)return 70;
    umask(077);
    if(close_range(3,~0U,0))return 70;
    struct sigaction action={.sa_handler=capture};
    sigemptyset(&action.sa_mask);
    if(sigaction(SIGHUP,&action,NULL)||sigaction(SIGTERM,&action,NULL)||
       sigaction(SIGINT,&action,NULL)||signal(SIGPIPE,SIG_IGN)==SIG_ERR)return 70;
    pid_t child=fork();
    if(child<0)return 70;
    if(!child){
        pid_t parent=getppid();
        if(prctl(PR_SET_PDEATHSIG,SIGHUP,0,0,0)||parent==1||parent!=getppid())return 70;
        return run(sec);
    }
    close(0);close(1);close(2);
    int status;
    for(;;){
        if(caught){
            if(kill(child,caught)<0&&errno!=ESRCH)return 70;
            caught=0;
        }
        pid_t rc=waitpid(child,&status,0);
        if(rc==child)return WIFEXITED(status)?WEXITSTATUS(status):70;
        if(errno!=EINTR)return 70;
    }
}
