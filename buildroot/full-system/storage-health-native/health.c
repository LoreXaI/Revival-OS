/*
 * Thermal sampler. Native fast path for two in-sync ATA
 * members. Never issue an unguarded ATA command or call smartctl twice
 * for the same power observation. Only the evaluator publishes the protection gate.
 */
#define _GNU_SOURCE
#include <ctype.h>
#include <errno.h>
#include <fcntl.h>
#include <fnmatch.h>
#include <glob.h>
#include <limits.h>
#include <signal.h>
#include <stdbool.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>
#include "../storage-bbl.h"

#define RUN "/run/revival-storage-health"
#define STATE "/var/lib/revival-state"
#define LIB "/usr/libexec/revival/"
#define LOCK9 "/run/revival-raid-startup.lock"
#define EVAL LIB "storage-protection"
#define COMPAT LIB "health-compat.sh"
#define PATHS "/usr/sbin:/usr/bin:/sbin:/bin"
#define SAME(a,b) (strcmp((a),(b))==0)
#define LIST(...) ((char *[]){__VA_ARGS__,NULL})
#define COUNT(a) (sizeof(a)/sizeof((a)[0]))
#define REQ(test) do { if (!(test)) fail(__LINE__); } while (0)
#define FORMAT(dst,...) REQ(format(dst,sizeof(dst),__VA_ARGS__))
typedef long long number;
static volatile sig_atomic_t stopped;
static void interrupt(int sig) { stopped=sig; }
static void __attribute__((noreturn)) fail(int line)
{
#ifdef HEALTH_TRACE
    fprintf(stderr,"health-c failure %d\n",line);
#else
    (void)line;
#endif
    exit(1);
}
static bool __attribute__((format(printf,3,4))) format(char *s,size_t n,const char *fmt,...)
{
    va_list ap; va_start(ap,fmt);
    int len=vsnprintf(s,n,fmt,ap);
    va_end(ap);
    return len>=0 && (size_t)len<n;
}
static const char *base(const char *p) { const char *q=strrchr(p,'/'); return q?q+1:p; }
static bool absent(const char *p)
{
    struct stat s;
    return lstat(p,&s)<0 && errno==ENOENT;
}
static bool line(const char *p,char *buf,size_t n)
{
    FILE *f=fopen(p,"re");
    if (!f) return false;
    bool ok=fgets(buf,n,f) && strchr(buf,'\n');
    if (ok) *strchr(buf,'\n')=0;
    fclose(f);
    return ok;
}
#define LINE(path,buf) line(path,buf,sizeof(buf))
static bool attr(const char *dir,const char *name,char *v,size_t n)
{
    char path[PATH_MAX];
    return format(path,sizeof(path),"%s/%s",dir,name) && line(path,v,n);
}
#define ATTR(dir,name,v) attr(dir,name,v,sizeof(v))
static bool equal(const char *dir,const char *name,const char *value)
{
    char s[256]; return ATTR(dir,name,s) && SAME(s,value);
}
static bool digits(const char *p)
{
    return *p && !p[strspn(p,"0123456789")] && strlen(p)<=18;
}
static number integer(const char *v)
{
    REQ(digits(v) && (!v[1] || v[0]!='0'));
    return strtoll(v,NULL,10);
}
static int fields(char *s,char **v,int n)
{
    char *t,*save=NULL;
    int i=0;
    for (t=strtok_r(s," \t",&save);t;t=strtok_r(NULL," \t",&save)) {
        if (i>=n) return -1;
        v[i++]=t;
    }
    return i;
}
#define FIELDS(buf,t) fields(buf,t,COUNT(t))
static int run(char **argv,char *out,size_t cap,bool guard)
{
    int p[2];
    REQ(!stopped);
    if (out) REQ(pipe2(p,O_CLOEXEC)==0);
    pid_t pid=fork();
    REQ(pid>=0);
    if (!pid) {
        if (out) {
            if (dup2(p[1],1)<0) _exit(126);
            close(p[0]); close(p[1]);
        }
        if (guard) {
            if (dup2(1,2)<0) _exit(126);
            close(4); close(8); close(9);
        }
        execvp(argv[0],argv);
        _exit(127);
    }
    bool ok=true;
    if (out) {
        close(p[1]);
        size_t used=0;
        char tmp[1024];
        while (1) {
            ssize_t n=read(p[0],tmp,sizeof(tmp));
            if (n<0 && errno==EINTR) continue;
            if (n<=0) { if (n<0) ok=false; break; }
            if (used+(size_t)n>=cap || memchr(tmp,0,n)) ok=false;
            else { memcpy(out+used,tmp,n); used+=n; }
        }
        close(p[0]); out[used]=0;
    }
    int status;
    pid_t got;
    do got=waitpid(pid,&status,0); while (got<0 && errno==EINTR);
    REQ(ok && got==pid && !stopped);
    return WIFEXITED(status)?WEXITSTATUS(status):128+WTERMSIG(status);
}
static void lock(int fd,const char *path)
{
    int f=open(path,O_WRONLY|O_CREAT|O_NOFOLLOW|O_NONBLOCK,0600);
    struct stat st;
    REQ(f>=0 && fstat(f,&st)==0 && S_ISREG(st.st_mode) && st.st_uid==0 && st.st_nlink==1);
    if (f!=fd) { REQ(dup2(f,fd)==fd); close(f); }
    REQ(setenv("REVIVAL_LOCK_ROLE","health-thermal",1)==0);
    int rc=run(LIST(EVAL,"try-lock",fd==8?"8":"9"),NULL,0,false);
    REQ(unsetenv("REVIVAL_LOCK_ROLE")==0);
    if (rc) exit(rc);
}
static number ticks(void)
{
    char buf[2048],*v[80];
    if (!LINE("/proc/self/stat",buf)) return -1;
    char *p=strrchr(buf,')');
    if (!p || FIELDS(p+1,v)<15) return -1;
    return integer(v[11])+integer(v[12])+integer(v[13])+integer(v[14]);
}

/* The mounted ext4 volume and both partition 3 links must agree with the
 * RAID owner and the kernel. Other profiles run the original shell sampler
 * before any power probe or publication. */
static char array[PATH_MAX],array_name[128],system_device[64]="null";
static char mdseq[32],mddev[32],mount_id[32];
static bool normalized_uuid(char *s)
{
    char *p=s;
    for (char *c=s;*c;c++) {
        if (*c=='-' || *c==':') continue;
        if (!isxdigit((unsigned char)*c)) return false;
        *p++=tolower((unsigned char)*c);
    }
    *p=0; return p-s==32;
}
static bool valid_name(const char *s)
{
    return s[0]=='s' && s[1]=='d' && strlen(s)>=3 && strlen(s)<=5 &&
        !s[2+strspn(s+2,"abcdefghijklmnopqrstuvwxyz")];
}
static bool devnum(const char *s)
{
    size_t i=strspn(s,"0123456789");
    return i && s[i]==':' && digits(s+i+1) && i<=10;
}
#include "policy.h"
static bool mounted(void)
{
    FILE *f=fopen("/proc/self/mountinfo","re");
    if (!f) return false;
    char buf[8192],*v[128],path[PATH_MAX],root[PATH_MAX];
    int count=0; bool found=false,ok=true;
    while (fgets(buf,sizeof(buf),f)) {
        char *end=strchr(buf,'\n');
        if (!end) { ok=false; break; }
        *end=0;
        int n=FIELDS(buf,v);
        if (n<9) { ok=false; break; }
        policy_mount(v,n);
        if (SAME(v[3],"/") && SAME(v[4],"/") && devnum(v[2])) {
            FORMAT(path,"/sys/dev/block/%s",v[2]);
            if (realpath(path,root) && !fnmatch("/sys/devices/*/usb[0-9]*/*",root,0)) {
                if (format(path,sizeof(path),"%s/partition",root) && !access(path,R_OK))
                    *strrchr(root,'/')=0;
                if (valid_name(base(root))) FORMAT(system_device,"\"/dev/%s\"",base(root));
            }
        }
        if (!SAME(v[4],"/srv/revival/data")) continue;
        count++;
        if (!SAME(v[0],mount_id) || !SAME(v[2],mddev) || !SAME(v[3],"/")) continue;
        for (int i=6;i+1<n;i++)
            if (SAME(v[i],"-") && SAME(v[i+1],"ext4")) found=true;
    }
    ok=ok && !ferror(f);
    fclose(f);
    return ok && found && count==1;
}
static bool raid(void)
{
    char path[PATH_MAX],s[1024],*v[5],uuid[128];
    const char *p="/run/revival-raid-write.owner";
    int count=5;
    if (absent(p)) { p="/run/revival-raid-startup.owner"; count=4; }
    struct stat st;
    if (lstat(p,&st) || !S_ISREG(st.st_mode) || !LINE(p,s) || FIELDS(s,v)!=count ||
        !digits(v[0]) || !devnum(v[1]) || !digits(v[count-1]) || !normalized_uuid(v[2])) return false;
    FORMAT(mdseq,"%s",v[0]); FORMAT(mddev,"%s",v[1]); FORMAT(mount_id,"%s",v[count-1]);
    FORMAT(path,"/sys/dev/block/%s",mddev);
    if (!realpath(path,array) || strncmp(array,"/sys/",5) ||
        strncmp(base(array),"md",2) || !digits(base(array)+2)) return false;
    FORMAT(array_name,"%s",base(array));
    FORMAT(path,"%s/md/uuid",array);
    if (!absent(path) && (!LINE(path,uuid) || !normalized_uuid(uuid) || !SAME(v[2],uuid))) return false;
    return equal(array,"dev",mddev) && equal(array,"diskseq",mdseq) && mounted() &&
        equal(array,"md/level","raid1") && equal(array,"md/raid_disks","2") &&
        equal(array,"md/degraded","0") && equal(array,"md/sync_action","idle");
}
struct disk {
    char dir[PATH_MAX],dev[64],name[8],seq[32],wwid[160],id[65],key[70];
};
static struct disk disks[2];
static bool member(int role,struct disk *d)
{
    char p[PATH_MAX],part[PATH_MAX],rd[32],real[PATH_MAX],name[16];
    struct stat st;
    FORMAT(rd,"md/rd%d/state",role);
    FORMAT(p,"%s/md/rd%d/block",array,role);
    if (!equal(array,rd,"in_sync") || !realpath(p,part) ||
        !fnmatch("*/usb[0-9]*/*",part,0) || fnmatch("/sys/devices/*/ata[0-9]*/*/block/sd*/sd*",part,0) ||
        !equal(part,"partition","3")) return false;
    FORMAT(name,"%s",base(part)); *strrchr(part,'/')=0;
    if (!valid_name(base(part))) return false;
    FORMAT(d->name,"%s",base(part)); FORMAT(d->dir,"%s",part);
    FORMAT(p,"%s3",d->name);
    if (!SAME(name,p) || !equal(part,"queue/rotational","1")) return false;
    FORMAT(p,"/sys/block/%s",d->name); FORMAT(d->dev,"/dev/%s",d->name);
    if (!realpath(p,real) || !SAME(real,part) || lstat(d->dev,&st) || !S_ISBLK(st.st_mode)) return false;
    if (!ATTR(part,"diskseq",d->seq) || !digits(d->seq)) return false;
    if (!ATTR(part,"device/wwid",d->wwid) || strlen(d->wwid)<12 || strlen(d->wwid)>128 ||
        (strncmp(d->wwid,"naa.",4) && strncmp(d->wwid,"eui.",4) && strncmp(d->wwid,"t10.",4)) ||
        d->wwid[strspn(d->wwid,"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_. -")])
        d->wwid[0]=0;
    return true;
}
static bool no_extra(const char *pattern)
{
    glob_t g={0};
    int r=glob(pattern,0,NULL,&g);
    bool ok=r==0 || r==GLOB_NOMATCH;
    for (size_t i=0;ok && i<g.gl_pathc;i++) {
        char path[PATH_MAX];
        ok=realpath(g.gl_pathv[i],path) && (SAME(path,disks[0].dir) ||
           SAME(path,disks[1].dir) || !fnmatch("*/usb[0-9]*/*",path,0));
    }
    globfree(&g);
    return ok;
}
#include "identity.h"
static void fingerprint(struct disk *d)
{
    if (*d->wwid && !SAME(disks[0].wwid,disks[1].wwid)) {
#ifdef HEALTH_NETTLE
        REQ(!stopped && health_identity(d->wwid,d->id) && !stopped);
#else
        int p[2]; char out[256];
        REQ(pipe(p)==0);
        size_t n=strlen(d->wwid);
        REQ(write(p[1],d->wwid,n)==(ssize_t)n && close(p[1])==0);
        int in=dup(0);
        REQ(in>=0 && dup2(p[0],0)==0);
        close(p[0]);
        REQ(run(LIST("sha256sum"),out,sizeof(out),false)==0 && strspn(out,"0123456789abcdef")==64);
        REQ(dup2(in,0)==0); close(in);
        out[64]=0; FORMAT(d->id,"%s",out);
#endif
        FORMAT(d->key,"w%s",d->id);
    } else FORMAT(d->key,"v%s",d->seq);
}
static bool ordinary(void)
{
    struct stat s;
    if (!absent("/run/revival-storage-maintenance/active") ||
        (!absent(STATE "/storage-events/smart-failed-identities") &&
         (lstat(STATE "/storage-events/smart-failed-identities",&s) || !S_ISREG(s.st_mode) || s.st_size)))
        return false;
    glob_t g={0};
    int r=glob("/run/revival-storage-maintenance/*/active",0,NULL,&g);
    globfree(&g);
    if (r!=GLOB_NOMATCH || !raid() || !member(0,&disks[0]) || !member(1,&disks[1]) ||
        SAME(disks[0].dir,disks[1].dir) || !no_extra("/sys/block/sd*")) return false;
    for (int i=0;i<2;i++) {
        struct disk *d=&disks[i];
        fingerprint(d);
        char path[PATH_MAX];
        FORMAT(path,RUN "/failed-%s",d->key);
        if (!absent(path)) return false;
        FORMAT(path,"%s/%s3/holders/*",d->dir,d->name);
        glob_t hg={0};
        r=glob(path,0,NULL,&hg);
        bool ok=r==GLOB_NOMATCH || (!r && hg.gl_pathc==1 && SAME(base(hg.gl_pathv[0]),array_name));
        globfree(&hg);
        if (!ok) return false;
    }
    return true;
}
static bool unchanged(const struct disk *d)
{
    char w[160];
    return equal(d->dir,"diskseq",d->seq) &&
        (!*d->wwid || (ATTR(d->dir,"device/wwid",w) && SAME(w,d->wwid)));
}
static char filenames[3][PATH_MAX];
static FILE *status,*thermal,*protection;
static void cleanup(void)
{
    for (int i=0;i<3;i++) if (filenames[i][0]) unlink(filenames[i]);
}
static FILE *stage(int i,const char *prefix)
{
    char file[PATH_MAX];
    FORMAT(file,RUN "/%s.XXXXXX",prefix);
    int fd=mkostemp(file,O_CLOEXEC);
    REQ(fd>=0);
    FORMAT(filenames[i],"%s",file);
    FILE *f=fdopen(fd,"w+"); REQ(f);
    return f;
}
static void __attribute__((format(printf,2,3))) record(const char *path,const char *fmt,...)
{
    char tmp[PATH_MAX]; FORMAT(tmp,RUN "/.record.XXXXXX");
    int fd=mkostemp(tmp,O_CLOEXEC);
    REQ(fd>=0);
    va_list ap; va_start(ap,fmt);
    int n=vdprintf(fd,fmt,ap);
    va_end(ap);
    if (close(fd) || n<=0 || stopped || rename(tmp,path)) { unlink(tmp); fail(__LINE__); }
}
static void notice(const char *key,const char *value,const char *priority)
{
    char file[PATH_MAX],prev[128],msg[160];
    FORMAT(file,RUN "/notice-%s",key);
    if (LINE(file,prev) && SAME(prev,value)) return;
    record(file,"%s\n",value);
    if (priority) {
        FORMAT(msg,"%s %s",key,value);
        (void)run(LIST("logger","-p",(char *)priority,"-t","revival-storage-health","--",msg),NULL,0,false);
    }
}
static number now,period=30,power_ticks,smart_ticks,started;
static char timer[16]="default",code[8],raid_at[32]="null";
static bool raid_quiet;
static bool load_policy(void)
{
    if (absent(STATE "/storage-standby") && absent(STATE "/storage-maintenance")) return false;
    unsigned minutes;
    char standby[5];
    bool native=read_policy(&minutes,standby);
    if (native) {
        period=minutes;
        if (!*standby) return true;
        FORMAT(timer,"%s",standby);
        notice("standby-policy","configured",NULL);
    } else {
        char b[128]; char *v[2];
        REQ(run(LIST("/bin/sh",LIB "health-policy.sh"),b,sizeof(b),false)==0 && strchr(b,'\n'));
        *strchr(b,'\n')=0;
        REQ(FIELDS(b,v)==2);
        period=integer(v[0]); REQ(period>=5 && period<=120 && period%5==0);
        FORMAT(timer,"%s",v[1]);
    }
    if (SAME(timer,"off")) FORMAT(code,"0");
    else if (!SAME(timer,"default") && !SAME(timer,"invalid")) {
        number minutes=integer(timer);
        REQ(minutes>=30 && minutes<=120 && minutes%30==0);
        FORMAT(code,"%lld",240+minutes/30);
    }
    return native;
}
static void raid_activity(void)
{
    char buf[1024],prev[PATH_MAX+128],*v[32],*old[5];
    if (!ATTR(array,"stat",buf) || FIELDS(buf,v)<9 || !digits(v[0]) || !digits(v[4])) return;
    if (LINE(RUN "/raid-io",prev) && FIELDS(prev,old)==5 && SAME(old[0],array) && SAME(old[1],mdseq)
        && digits(old[2]) && digits(old[3]) && integer(v[0])>=integer(old[2]) && integer(v[4])>=integer(old[3])) {
        if (!SAME(old[2],v[0]) || !SAME(old[3],v[4])) FORMAT(raid_at,"%lld",now);
        else {
            REQ(SAME(old[4],"null") || digits(old[4]));
            FORMAT(raid_at,"%s",old[4]);
            raid_quiet=SAME(v[8],"0") && (SAME(raid_at,"null") || now-integer(raid_at)>75);
        }
    }
    record(RUN "/raid-io","%s %s %s %s %s\n",array,mdseq,v[0],v[4],raid_at);
}
#ifdef HEALTH_PASSIVE
#include "passive.h"
#endif
static char *probe(struct disk *d)
{
    REQ(unchanged(d));
    number t=ticks();
#ifdef HEALTH_PASSIVE
    char *result=health_passive(d);
    REQ(!stopped);
#else
    char out[8192],*save=NULL;
    int rc=run(LIST("timeout","-k","1","4","smartctl","-d","sat,16","-n","standby,90,91",d->dev),
               out,sizeof(out),true);
    char *result="unknown";
    for (char *p=strtok_r(out,"\n",&save);p;p=strtok_r(NULL,"\n",&save)) {
        if (rc==90 && (SAME(p,"Device is in STANDBY mode, exit(90)") ||
             SAME(p,"Device is in STANDBY_Y mode, exit(90)"))) result="standby";
        if (!rc && (SAME(p,"Device is in ACTIVE or IDLE mode") || SAME(p,"Device is in ACTIVE_NV_UP mode") ||
             SAME(p,"Device is in IDLE mode") || SAME(p,"Device is in IDLE_A mode") ||
             SAME(p,"Device is in IDLE_B mode") || SAME(p,"Device is in IDLE_C mode"))) result="spinning";
    }
#endif
    number end=ticks();
    if (t>=0 && end>=t) power_ticks+=end-t;
    REQ(unchanged(d));
    return result;
}
static void delegate(int role,struct disk *d,char *stats,char *power,bool probed)
{
    char rs[8],ts[32],minutes[16],output[32768];
    FORMAT(rs,"%d",role); FORMAT(ts,"%lld",now); FORMAT(minutes,"%lld",period);
    REQ(unchanged(d) && fflush(thermal)==0 && fflush(protection)==0);
    REQ(run(LIST("/bin/sh",COMPAT,"disk",rs,d->dir,d->seq,stats,power,probed?"yes":"no",ts,
                 minutes,timer,code,array,array_name,raid_at,raid_quiet?"yes":"no",
                 filenames[1],filenames[2],d->id),output,sizeof(output),false)==0);
    char *end=strchr(output,'\n');
    REQ(end && output[0]=='{' && end[-1]=='}');
    *end++=0;
    char *nl=strchr(end,'\n'); REQ(nl && !nl[1]); *nl=0;
    smart_ticks+=integer(end);
    REQ(unchanged(d) && fseek(thermal,0,SEEK_END)==0 && fseek(protection,0,SEEK_END)==0);
    REQ(fputs(output,status)>=0);
}
static bool numeric_or_null(const char *v) { return SAME(v,"null") || digits(v); }
static void diagnostics(int role,const struct disk *d,bool cached,char **firmware,char **health,
                        bool *complete,char **age,char *json,size_t cap)
{
    static char header[256];
    char path[128],*v[5];
    FORMAT(path,RUN "/diagnostic-%d",role);
    FILE *f=fopen(path,"re");
    if (cached && f && fgets(header,sizeof(header),f) && strchr(header,'\n') && fgets(json,cap,f)
        && strchr(json,'\n') && json[0]=='{') {
        *strchr(header,'\n')=0; *strchr(json,'\n')=0;
        if (FIELDS(header,v)==5 && SAME(v[0],d->seq) && digits(v[3]) && json[strlen(json)-1]=='}') {
            REQ(!v[1][strspn(v[1],"abcdefghijklmnopqrstuvwxyz")] &&
                !v[2][strspn(v[2],"abcdefghijklmnopqrstuvwxyz")]);
            *firmware=v[1]; *health=v[2]; *complete=SAME(v[4],"yes");
            *age=now-integer(v[3])>=period*60?"stale":"fresh";
            fclose(f); return;
        }
    }
    if (f) fclose(f);
    *firmware=*health="unknown"; *complete=false; *age="unavailable";
    REQ(format(json,cap,"{\"evidence\":[],\"attributes\":[],\"self_test\":null,\"error_count\":null,\"trends\":[]}"));
}
struct observation {
    char stats[128],timeouts[32],pm[64],powerfile[128],prev[512],*old[15],probe_at[32];
    bool reuse,valid;
};
static struct observation observations[2];
static void observe(int role)
{
    struct disk *d=&disks[role];
    struct observation *o=&observations[role];
    char path[128],b[1024],*v[32];
    REQ(unchanged(d));
    if (!ATTR(d->dir,"device/power/runtime_status",o->pm)) o->pm[0]=0;
    FORMAT(o->timeouts,"null");
    if (ATTR(d->dir,"device/iotmo_cnt",b)) {
        if (!strncmp(b,"0x",2) && b[2] && strlen(b)<=10 && !b[2+strspn(b+2,"0123456789abcdefABCDEF")])
            FORMAT(o->timeouts,"%llu",strtoull(b,NULL,16));
        else if (digits(b) && strlen(b)<=10) FORMAT(o->timeouts,"%llu",strtoull(b,NULL,10));
    }
    REQ(ATTR(d->dir,"stat",b) && FIELDS(b,v)>=17 && digits(v[0]) && digits(v[4]) &&
        digits(v[11]) && digits(v[15]) && digits(v[8]));
    FORMAT(o->stats,"%s:%s:%s:%s:%s",v[0],v[4],v[11],v[15],v[8]);
    FORMAT(o->powerfile,RUN "/power-%d",role);
    char **p=o->old;
    o->valid=LINE(o->powerfile,o->prev) && FIELDS(o->prev,o->old)==15 &&
        SAME(p[0],d->seq) && SAME(p[4],d->key);
    if (!o->valid) return;
    FORMAT(path,RUN "/notice-probe-%d",role);
    char available[64]; FORMAT(available,"%s available",d->name);
    /* Retain the qualified observation sequence. Eligibility here is
     * informational only. The power probe below always uses the 15 s limit. */
    o->reuse=raid_quiet && *d->id && SAME(o->pm,"active") && SAME(p[2],"standby") &&
        SAME(p[1],o->stats) && SAME(v[8],"0") && !SAME(o->timeouts,"null") &&
        SAME(p[3],o->timeouts) && digits(p[5]) && now>=integer(p[5]) && now-integer(p[5])<60;
    char previous[64];
    o->reuse=o->reuse && LINE(path,previous) && SAME(previous,available);
}
static bool recent_io(const char *old,const char *cur)
{
    for (int i=0;i<2;i++) {
        const char *a=strchr(old,':'),*b=strchr(cur,':');
        REQ(a && b);
        if (a-old!=b-cur || memcmp(old,cur,a-old)) return true;
        old=a+1; cur=b+1;
    }
    return false;
}
static void details(const struct disk *d,char *model,char *port,char *capacity)
{
    char v[256];
    if (ATTR(d->dir,"device/model",v)) {
        for (char *p=v;*p;p++) if (!isalnum((unsigned char)*p) && !strchr("_. +()-",*p)) *p='?';
        size_t n=strlen(v);
        while (n && v[n-1]==' ') v[--n]=0;
        if (n) REQ(format(model,64,"\"%.48s\"",v));
    }
    if (ATTR(d->dir,"size",v) && digits(v) && strlen(v)<=13 && strtoll(v,NULL,10)>0)
        REQ(format(capacity,32,"%lld",strtoll(v,NULL,10)*512));
    const char *p=d->dir,*last=NULL;
    while ((p=strstr(p,"/ata"))) last=p+=4;
    if (last && isdigit((unsigned char)*last) && last[strspn(last,"0123456789")]=='/')
        REQ(format(port,32,"\"ata%.*s\"",(int)strspn(last,"0123456789"),last));
}
static void sample(int role)
{
    struct disk *d=&disks[role];
    struct observation *o=&observations[role];
    char **p=o->old;
    char buf[512],path[128],*v[8],timerbuf[128],*tv[5],diag[24576];
    char *last="unavailable",*temp="null",*samp="null",*reallocs="null",*pending="null",*uncorr="null";
    FORMAT(path,RUN "/drive-%d",role);
    bool cached=LINE(path,buf) && FIELDS(buf,v)==8 && SAME(v[0],d->seq);
    if (cached) {
        REQ(digits(v[2]) && (SAME(v[3],"healthy") || SAME(v[3],"warning") || SAME(v[3],"failed")) &&
            numeric_or_null(v[4]) && numeric_or_null(v[5]) && numeric_or_null(v[6]) && numeric_or_null(v[7]));
        samp=v[2]; last=v[3]; temp=v[4]; reallocs=v[5]; pending=v[6]; uncorr=v[7];
    }
    char *firmware,*health,*age;
    bool complete;
    diagnostics(role,d,cached,&firmware,&health,&complete,&age,diag,sizeof(diag));
    bool good=cached && complete && SAME(last,"healthy") && SAME(firmware,"passed") &&
        SAME(health,"good") && !SAME(temp,"null");
    char *previous="unknown",*attempt="-",*activity="null",*cause="null",*pat="-";
    number quiet=now,acqs=0,deferred=0,wakes=0,probes=0,attempts=0;
    bool io=false,timeout=false;
    char act[32];
    if (o->valid) {
        previous=p[2]; pat=p[5]; quiet=integer(p[6]); activity=p[7]; attempt=p[8];
        acqs=integer(p[9]); deferred=integer(p[10]); wakes=integer(p[11]); cause=p[12];
        probes=integer(p[13]); attempts=integer(p[14]);
        REQ(numeric_or_null(activity) && (SAME(cause,"null") || SAME(cause,"unknown") || SAME(cause,"block-io")));
        timeout=digits(p[3]) && digits(o->timeouts) && integer(o->timeouts)>integer(p[3]);
        io=recent_io(p[1],o->stats);
        if (io) { FORMAT(act,"%lld",now); activity=act; }
        if (!SAME(p[1],o->stats) || !SAME(strrchr(o->stats,':')+1,"0")) quiet=now;
    }
    number stamp=cached?integer(samp):0,elapsed=now-stamp;
    char *power,*result="deferred",*refresh="not-due";
    bool probed=false;
    REQ(unchanged(d));
    if (SAME(o->pm,"suspended") || SAME(o->pm,"suspending") || SAME(o->pm,"resuming"))
        power="host-suspended";
    else if (!SAME(pat,"-") && now-integer(pat)<15 && !io && !SAME(previous,"host-suspended"))
        power=previous;
    else {
        power=probe(d); probed=true; probes++;
        FORMAT(o->probe_at,"%lld",now); pat=o->probe_at;
    }
    /* Keep a single owner of the optional confirmation record.  Only a
     * new power observation can need the history across unknown.  Disk
     * handoff uses this observation, the same sample lock and counters. */
    if (o->valid && probed) {
        bool capture=SAME(previous,"standby") && SAME(power,"unknown");
        bool follow=SAME(previous,"unknown") &&
                    (SAME(power,"unknown") || SAME(power,"spinning"));
        if (follow) {
            struct stat st;
            FORMAT(path,RUN "/confirmed-%d",role);
            follow=!lstat(path,&st) && S_ISREG(st.st_mode);
        }
        if (capture || follow) {
            delegate(role,d,o->stats,power,probed);
            return;
        }
    }
    bool wake=SAME(previous,"standby") && SAME(power,"spinning");
    if (wake) { wakes++; cause=io?"block-io":"unknown"; }
    char *tr=timer,*energy=SAME(timer,"default")?"firmware-default":"unknown";
    number failures=0,applied_at=0;
    if (*code) {
        FORMAT(path,RUN "/timer-%d",role);
        if (LINE(path,timerbuf) && FIELDS(timerbuf,tv)==5 && SAME(tv[0],d->seq) && SAME(tv[1],code)
            && (SAME(tv[2],"applied") || SAME(tv[2],"failed")) && digits(tv[3]) && digits(tv[4])) {
            tr=tv[2]; failures=integer(tv[3]); applied_at=integer(tv[4]);
            if (SAME(tr,"applied")) energy=SAME(code,"0")?"disabled":"ata-native";
        } else if (absent(path) && !SAME(power,"spinning")) tr=SAME(power,"standby")?"standby":"unknown";
        else { delegate(role,d,o->stats,power,probed); return; }
    }
    char until[32]="-";
    if (SAME(power,"standby")) result=refresh="standby";
    else if (SAME(power,"unknown")) result=refresh="power-unknown";
    else if (SAME(power,"host-suspended")) refresh="power-unknown";
    else {
        REQ(SAME(power,"spinning"));
        bool native=SAME(energy,"ata-native");
        number retry=SAME(attempt,"-")?21600:now-integer(attempt);
        bool hot=!SAME(temp,"null") && integer(temp)>=35;
        bool thermal_io=io || (!SAME(raid_at,"null") && integer(raid_at)<=now && now-integer(raid_at)<=75);
        number end=0;
        if (native) {
            number from=quiet;
            if (applied_at<=now && applied_at>from) from=applied_at;
            if (!SAME(attempt,"-") && integer(attempt)>from) from=integer(attempt);
            end=from+integer(timer)*60+60;
            if (now<end && now-quiet>75 && raid_quiet && !hot && !timeout && !wake && good)
                FORMAT(until,"%lld",end);
        }
        bool fresh=((hot || timeout) && retry>=30 && (elapsed>=30 || !cached))
           || (wake && retry>=30) || (!cached && retry>=210)
           || (thermal_io && (elapsed>=210 || wake) && retry>=30)
           || (elapsed>=210 && (native?now>=end:retry>=210));
        if (fresh) { delegate(role,d,o->stats,power,probed); return; }
        if (elapsed>=210) refresh="quiet";
    }
    char key[64],msg[64],prev[64];
    FORMAT(key,"probe-%d",role);
    if (SAME(result,"power-unknown") || SAME(result,"standby")) {
        bool bad=SAME(result,"power-unknown");
        FORMAT(msg,"%s %s",d->name,bad?result:"available");
        notice(key,msg,bad?"daemon.warning":NULL);
    }
    REQ(unchanged(d));
    if (SAME(refresh,"quiet") || ((SAME(refresh,"standby") || SAME(refresh,"power-unknown")) &&
         elapsed>=period*60)) deferred++;
    record(o->powerfile,"%s %s %s %s %s %s %lld %s %s %lld %lld %lld %s %lld %lld\n",
        d->seq,o->stats,power,o->timeouts,d->key,pat,quiet,activity,attempt,acqs,deferred,wakes,cause,probes,attempts);
    FORMAT(path,RUN "/notice-probe-%d",role);
    FORMAT(msg,"%s unavailable",d->name);
    bool unavailable=LINE(path,prev) && SAME(prev,msg);
    bool spin=SAME(power,"spinning");
    char *fan=(complete && !(spin && (SAME(last,"failed") || unavailable)))?temp:"null";
    if (SAME(fan,"null")) FORMAT(until,"-");
    REQ(fprintf(thermal,"%d %s %s %s %s %s %s\n",role,d->name,d->seq,power,fan,samp,until)>0);
    REQ(fprintf(protection,"%s %s %s %s %s %s %s - %s\n",d->seq,d->name,power,
        spin && !unavailable && cached?samp:"-",spin && !unavailable && !SAME(fan,"null")?fan:"-",
        firmware,health,*d->id?d->id:"-")>0);
    char model[64]="null",port[32]="null",capacity[32]="null",id[72]="null",wake_json[32]="null";
    details(d,model,port,capacity);
    if (*d->id) FORMAT(id,"\"%s\"",d->id);
    if (!SAME(cause,"null")) FORMAT(wake_json,"\"%s\"",cause);
    REQ(fprintf(status,"{\"name\":\"%s\",\"state\":\"%s\",\"temperature_c\":%s,"
        "\"reallocated_sectors\":%s,\"pending_sectors\":%s,\"uncorrectable_sectors\":%s,"
        "\"last_smart_state\":\"%s\",\"sampled_uptime_seconds\":%s,\"power_state\":\"%s\",\"timer_state\":\"%s\","
        "\"identity\":%s,\"bay\":null,\"ata_port\":%s,\"model\":%s,\"capacity_bytes\":%s,\"raid_membership\":\"%s\",\"kernel_timeouts\":%s,"
        "\"energy\":{\"mode\":\"%s\",\"last_activity_uptime_seconds\":%s,\"quiet_seconds\":%lld,\"smart_refresh\":\"%s\","
        "\"smart_acquisitions\":%lld,\"smart_attempts\":%lld,\"smart_deferred\":%lld,\"power_probes\":%lld,"
        "\"observed_wakes\":%lld,\"last_wake_cause\":%s,\"timer_failures\":%lld},"
        "\"diagnostics\":{\"health\":\"%s\",\"firmware\":\"%s\",\"freshness\":\"%s\",%s}",
        d->name,result,temp,reallocs,pending,uncorr,last,samp,power,tr,id,port,model,capacity,array_name,o->timeouts,
        energy,activity,now-quiet,refresh,acqs,attempts,deferred,probes,wakes,wake_json,failures,health,firmware,age,diag+1)>0);
}
static void account(void)
{
    number end=ticks();
    if (started<0 || end<started) { REQ(fputs("null",status)>=0); return; }
    number smart=0,power=0,cache=0;
    char linebuf[128],*v[3];
    if (!absent(RUN "/cpu-totals")) {
        REQ(LINE(RUN "/cpu-totals",linebuf) && FIELDS(linebuf,v)==3);
        power=integer(v[0]); smart=integer(v[1]);
        cache=linebuf[0] && v[2][0]=='-'?-integer(v[2]+1):integer(v[2]);
    }
    cache+=end-started-power_ticks-smart_ticks; power+=power_ticks; smart+=smart_ticks;
    record(RUN "/cpu-totals","%lld %lld %lld\n",power,smart,cache);
    REQ(fprintf(status,"{\"clock_ticks_per_second\":100,\"power_probe_ticks\":%lld,"
        "\"smart_acquisition_ticks\":%lld,\"cache_and_policy_ticks\":%lld}",power,smart,cache)>0);
}
static void publish(void)
{
    REQ(fflush(status)==0 && !ferror(status) && fchmod(fileno(status),0644)==0 && fclose(status)==0);
    REQ(!ferror(thermal) && fclose(thermal)==0);
    REQ(!ferror(protection) && fflush(protection)==0 && fseek(protection,0,SEEK_SET)==0);
    REQ(!stopped && rename(filenames[0],RUN "/status.json")==0); filenames[0][0]=0;
    REQ(!stopped && rename(filenames[1],RUN "/thermal")==0); filenames[1][0]=0;
    int fd=open(filenames[2],O_RDONLY|O_NOFOLLOW);
    struct stat s,t;
    REQ(fd>=0 && !fstat(fd,&s) && !fstat(fileno(protection),&t) && s.st_ino==t.st_ino && s.st_dev==t.st_dev);
    REQ(fclose(protection)==0 && dup2(fd,0)==0 && close(fd)==0 && !unlink(filenames[2]));
    filenames[2][0]=0;
    REQ(close(9)==0 && !stopped);
    if (!absent(RUN "/stopping")) exit(76);
    execl(EVAL,EVAL,"submit",(char *)NULL);
    fail(__LINE__);
}
int main(int argc,char **argv)
{
    if (argc==3 && SAME(argv[1],"bbl")) {
        struct bbl_result r=bbl_scan(argv[2]);
        char json[BBL_JSON_SIZE];
        if (!bbl_json(&r,json,sizeof(json)) || puts(json)==EOF || fflush(stdout)) return 1;
        return r.status==BBL_CLEAR ? 0 : r.status==BBL_UNKNOWN ? 4 : 3;
    }
    if (argc!=2 || !SAME(argv[1],"thermal")) return 2;
    REQ(geteuid()==0 && setenv("PATH",PATHS,1)==0 && setenv("LC_ALL","C",1)==0);
    umask(077);
    struct stat st;
    REQ((mkdir(RUN,0755)==0 || errno==EEXIST) && !lstat(RUN,&st) && S_ISDIR(st.st_mode)
        && !st.st_uid && !chmod(RUN,0755) && !access(EVAL,X_OK));
    lock(8,RUN "/sample.lock");
    if (!absent(RUN "/stopping")) return 76;
    lock(9,LOCK9);
    char b[128];
    REQ(LINE("/proc/uptime",b) && strchr(b,'.')); *strchr(b,'.')=0;
    now=integer(b); started=ticks();
    if (!ordinary()) {
        execl("/bin/sh","sh",COMPAT,"full",(char *)NULL);
        return 1;
    }
    char md[PATH_MAX],json[BBL_JSON_SIZE];
    FORMAT(md,"%s/md",array);
    struct bbl_result bbl=bbl_scan(md);
    REQ(bbl_json(&bbl,json,sizeof(json)));
    REQ(atexit(cleanup)==0);
    signal(SIGTERM,interrupt); signal(SIGINT,interrupt); signal(SIGHUP,interrupt);
    status=stage(0,"status"); thermal=stage(1,"thermal"); protection=stage(2,"protection");
    REQ(fprintf(thermal,"%lld\n",now)>0 && fprintf(protection,"%lld\n",now)>0);
    const char *raid_state=bbl.status==BBL_CLEAR ? "healthy" :
                          bbl.status==BBL_UNKNOWN ? "unavailable" : "warning";
    if (bbl.status==BBL_CLEAR) notice("raid","healthy","daemon.notice");
    load_policy(); raid_activity();
    if (bbl.status!=BBL_CLEAR) code[0]=0;
    REQ(fprintf(status,"{\"schema\":1,\"uptime_seconds\":%lld,\"raid\":{\"state\":\"%s\",\"degraded\":0,"
        "\"sync_action\":\"idle\",\"bbl\":%s},\"timer_policy\":\"%s\",\"system_device\":%s,\"bays\":[],\"disks\":[",now,raid_state,json,timer,system_device)>0);
    observe(0);
    sample(0);
    REQ(fputc(',',status)!=EOF);
    observe(1);
    sample(1);
    REQ(fputs("],\"cpu_usage\":",status)>=0);
    account();
    REQ(fputs("}\n",status)>=0);
    publish();
    return 1;
}
