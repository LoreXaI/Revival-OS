/* H3/S1 local health channel. No subprocesses, shell or network operations.
 * One trusted root per process. The host still checks freshness, deadlines,
 * baselines, identity digest, guard anchors and the independent IRQ channel. */
#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
#define _FILE_OFFSET_BITS 64
#include "health_reader.h"
#include "health_thermal.h"
#include "listener.h"
#include <nettle/sha2.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <limits.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <unistd.h>

#define MD "sys/block/md0/md/"
#define MAINT "run/revival-storage-maintenance/"
#define STATE "var/lib/revival-state/"
#define READER (O_CLOEXEC|O_RDONLY|O_NONBLOCK|O_NOCTTY)
#ifdef HEALTH_FIXTURE
#define SELF 407L
#define STORAGE_PIN "16b2f2236ae465db13aae9ce05152adfcb638ce72432d649fd1a13281d58248e"
#define THERMAL_PIN "4ac02d12dbcb53c1a0090e311d416ab4e24ae9d9d7358683dbb71d1ddf8b2512"
#define CHECKPOINT_PIN "e528d06a1da6d2383067bce4e86178f075ff59773387267c65c3a162f1fbe491"
#define OWNER getuid()
#define GROUP getgid()
#else
#define SELF ((long)getpid())
#define STORAGE_PIN "bfaabcb60e95c4ea61991155e88d273bf75a08306506f2fa0cfeb6613d639150"
#define THERMAL_PIN "ed2136726c46af599d860e280740a315d3b1eeb170d216b95fb9dd091302ecf4"
#define CHECKPOINT_PIN "78eb993906ffda00d16e8fc0815aa4932074301a8786993c9b5bc39ceece3ed6"
#define OWNER 0
#define GROUP 0
#endif

struct guard {
    int fd;
    const char *root,*kernel;
    enum thermal_profile profile;
    char spurious[64];
    struct listener_config listener;
};

static bool number(const char *s,uint64_t *v)
{
    if(!s || !*s || (s[0]=='0' && s[1]) || s[strspn(s,"0123456789")]) return false;
    errno=0;
    uintmax_t value=strtoumax(s,NULL,10);
    if(errno || value>UINT64_MAX) return false;
    *v=value;
    return true;
}

/* Transient bounded slices. Clear the cursor between stages, never reuse
 * a descriptor for published data. A read or close error loses the sample. */
static char arena[96*1024];
static size_t used;

static int regular(int root,const char *path,int flags)
{
    int fd=openat(root,path,READER|flags);
    struct stat st;
    if(fd<0) return -1;
    if(fstat(fd,&st)==0 && S_ISREG(st.st_mode)) return fd;
    close(fd);
    return -1;
}

static struct bytes get(int root,const char *path,size_t cap)
{
    struct bytes bad={0};
    if(cap>=sizeof(arena)-used) return bad;
    /* /proc/mounts is a kernel symlink to self/mounts. */
    int fd=regular(root,path,!strcmp(path,"proc/mounts") ? 0 : O_NOFOLLOW);
    if(fd<0) return bad;
    char *start=arena+used;
    size_t n=0;
    while(n<=cap){
        ssize_t got=read(fd,start+n,cap+1-n);
        if(got<0 && errno==EINTR) continue;
        if(got<0){ close(fd); return bad; }
        if(!got) break;
        n+=(size_t)got;
    }
    if(close(fd) || !n || n>cap || memchr(start,0,n)) return bad;
    start[n]=0;
    used+=n+1;
    return (struct bytes){start,n};
}

static char *line(int fd,const char *path,size_t cap)
{
    struct bytes b=get(fd,path,cap);
    if(b.n<2 || memchr(b.p,'\n',b.n)!=b.p+b.n-1 || memchr(b.p,'\r',b.n)) return NULL;
    char *text=(char *)b.p;
    text[b.n-1]=0;
    return text;
}

static enum presence presence(int fd,const char *path)
{
    struct stat st;
    if(!fstatat(fd,path,&st,AT_SYMLINK_NOFOLLOW)) return PRESENT;
    return errno==ENOENT ? ABSENT : UNREADABLE;
}

static bool storage(int fd)
{
    used=0;
    struct health_md m;
    m.gate=get(fd,"run/revival-storage-protection/gate",160);
    m.uptime=get(fd,"proc/uptime",128);
    m.mounts=get(fd,"proc/mounts",65536);
    m.action=get(fd,MD"sync_action",128);
    m.level=get(fd,MD"level",128);
    m.disks=get(fd,MD"raid_disks",128);
    m.min=get(fd,MD"sync_min",128);
    m.max=get(fd,MD"sync_max",128);
    m.speed_min=get(fd,MD"sync_speed_min",128);
    m.speed_max=get(fd,MD"sync_speed_max",128);
    m.degraded=get(fd,MD"degraded",128);
    m.mismatch=get(fd,MD"mismatch_cnt",128);
    m.ext4_errors=get(fd,"sys/fs/ext4/md0/errors_count",128);
    return health_md_check(&m)==REQUIRE_THERMAL;
}

static enum lock_probe lock_held(int dir,const char *path)
{
    int fd=regular(dir,path,O_NOFOLLOW);
    if(fd<0) return LOCK_UNKNOWN;
    int rc=flock(fd,LOCK_EX|LOCK_NB);
    bool busy=rc<0 && errno==EWOULDBLOCK;
    if(close(fd)) return LOCK_UNKNOWN;
    return busy ? REGULAR_NOFOLLOW_WOULD_BLOCK : LOCK_UNKNOWN;
}

static enum presence command(int fd,const char *name)
{
    const char *dirs[]={"usr/sbin","usr/bin","sbin","bin"};
    for(size_t i=0;i<sizeof(dirs)/sizeof(*dirs);++i){
        char path[64];
        int n=snprintf(path,sizeof(path),"%s/%s",dirs[i],name);
        if(n<0 || (size_t)n>=sizeof(path)) return UNREADABLE;
        struct stat st;
        if(!fstatat(fd,path,&st,0) && S_ISREG(st.st_mode) && !faccessat(fd,path,X_OK,0))
            return PRESENT;
    }
    return ABSENT;
}

static bool thermal(const struct guard *g)
{
    int fd=g->fd;
    used=0;
    struct thermal_readings r={.profile=g->profile};
    r.flock=command(fd,"flock");
    r.setsid=command(fd,"setsid");
    r.timeout=command(fd,"timeout");
    int dir=openat(fd,"run/revival-thermal",READER|O_NOFOLLOW|O_DIRECTORY);
    if(dir<0) return false;
    r.runtime_symlink=ABSENT;
    r.worker_lock=lock_held(dir,"worker.lock");
    r.stop=presence(dir,"stop");
    r.controller_lock=lock_held(fd,"run/revival-ts41x-thermal.lock");
#ifdef HEALTH_FIXTURE
    char *tty=line(fd,"dev/ttyS1",64);
    if(tty && !strcmp(tty,"synthetic ttyS1")) r.ttyS1_char=PRESENT;
#else
    struct stat st;
    if(!fstatat(fd,"dev/ttyS1",&st,AT_SYMLINK_NOFOLLOW) && S_ISCHR(st.st_mode))
        r.ttyS1_char=PRESENT;
#endif
    r.serial=get(fd,"proc/tty/driver/serial",16384);
    r.threshold=get(dir,"threshold",64);
    r.state=get(dir,"state",1024);
    r.uptime=get(fd,"proc/uptime",128);
    if(close(dir) || health_thermal_check(&r)!=REQUIRE_MAINTENANCE) return false;
    used=0;
    struct maintenance_readings m;
    m.active=presence(fd,MAINT"active");
    m.journal_active=presence(fd,STATE"storage-maintenance-journal/active");
    m.report=get(fd,MAINT"status.json",65536);
    return health_maintenance_check(&m)==REQUIRE_LISTENER;
}

static bool members(int fd,unsigned ages[2],uint64_t ids[2])
{
    used=0;
    struct health_members m;
    m.uptime=get(fd,"proc/uptime",128);
    m.diskseq[0]=get(fd,MD"rd0/block/../diskseq",32);
    m.diskseq[1]=get(fd,MD"rd1/block/../diskseq",32);
    m.publication=get(fd,"run/revival-storage-health/protection-input",65536);
    m.state[0]=get(fd,MD"rd0/state",128);
    m.state[1]=get(fd,MD"rd1/state",128);
    m.shutdown=presence(fd,"run/revival-supervision/shutdown");
    m.maintenance=presence(fd,"run/revival-supervision/maintenance");
    m.layout_hold=presence(fd,STATE"storage-layout-hold");
    m.layout_pending=presence(fd,STATE"storage-layout-integrity-pending");
    if(health_member_check(&m,ages)!=REQUIRE_IDENTITY) return false;
    for(int i=0;i<2;++i){
        char *s=(char *)m.diskseq[i].p;
        s[m.diskseq[i].n-1]=0;
        if(!number(s,&ids[i])) return false;
    }
    return true;
}

static void hex(struct sha256_ctx *ctx,char dst[65])
{
    static const char digits[]="0123456789abcdef";
    uint8_t bytes[32];
    sha256_digest(ctx,sizeof(bytes),bytes);
    for(unsigned i=0;i<32;++i){
        dst[2*i]=digits[bytes[i]>>4];
        dst[2*i+1]=digits[bytes[i]&15];
    }
    dst[64]=0;
}

static bool pinned(int root,const char *path,const char *expected,mode_t mode)
{
    int fd=regular(root,path,O_NOFOLLOW);
    if(fd<0) return false;
    struct stat saved,after;
    if(fstat(fd,&saved) || (mode &&
       ((saved.st_mode&07777)!=mode || saved.st_uid!=OWNER || saved.st_gid!=GROUP ||
        faccessat(root,path,(mode&0111)?R_OK|X_OK:R_OK,0)))){
        close(fd);
        return false;
    }
    struct sha256_ctx ctx;
    sha256_init(&ctx);
    size_t total=0;
    for(;;){
        ssize_t got=read(fd,arena,16384);
        if(got<0 && errno==EINTR) continue;
        if(!got) break;
        if(got<0 || total+(size_t)got>1024*1024){ close(fd); return false; }
        total+=(size_t)got;
        sha256_update(&ctx,(size_t)got,(uint8_t *)arena);
    }
    char digest[65];
    hex(&ctx,digest);
    bool same=!fstatat(root,path,&after,AT_SYMLINK_NOFOLLOW) &&
        saved.st_dev==after.st_dev && saved.st_ino==after.st_ino &&
        saved.st_uid==after.st_uid && saved.st_gid==after.st_gid &&
        saved.st_size==after.st_size && saved.st_mode==after.st_mode;
    return close(fd)==0 && total && same && !strcmp(expected,digest);
}

#define SLAVES "sys/block/md0/slaves"
static bool slave_names(int fd,char name[2][NAME_MAX+1])
{
    int d=openat(fd,SLAVES,READER|O_DIRECTORY|O_NOFOLLOW);
    if(d<0) return false;
    DIR *dir=fdopendir(d);
    if(!dir){ close(d); return false; }
    int n=0;
    bool ok=false;
    for(;;){
        errno=0;
        struct dirent *e=readdir(dir);
        if(!e){ ok=!errno && n==2; break; }
        const char *s=e->d_name;
        if(!strcmp(s,".") || !strcmp(s,"..")) continue;
        if(n==2 || s[0]=='.' || strlen(s)>NAME_MAX || strpbrk(s," \t\r\n")) break;
        struct stat st;
        if(fstatat(d,s,&st,AT_SYMLINK_NOFOLLOW) || !S_ISLNK(st.st_mode)) break;
        strcpy(name[n++],s);
    }
    return !closedir(dir) && ok && strcmp(name[0],name[1])!=0;
}

static void hash_text(struct sha256_ctx *ctx,const char *s,bool newline)
{
    sha256_update(ctx,strlen(s),(const uint8_t *)s);
    if(newline) sha256_update(ctx,1,(const uint8_t *)"\n");
}

/* readlink -f includes the absolute sysfs path. Follow the kernel's links
 * before resolving ../diskseq. Hash the C-locale order with no final LF. */
static bool identity(const struct guard *g,const uint64_t ids[2],char digest[65])
{
    int fd=g->fd;
    used=0;
    struct sha256_ctx ctx;
    sha256_init(&ctx);
    const char *fields[]={"proc/sys/kernel/random/boot_id","sys/block/md0/diskseq",MD"uuid"};
    for(unsigned i=0;i<3;++i){
        char *value=line(fd,fields[i],256);
        uint64_t n;
        if(!value || (i==1 && (!number(value,&n) || !n))) return false;
        hash_text(&ctx,value,true);
    }
    char names[2][NAME_MAX+1];
    if(!slave_names(fd,names)) return false;
    unsigned order=strcmp(names[0],names[1])>0,seen=0;
    for(unsigned i=0;i<2;++i){
        char path[PATH_MAX],resolved[PATH_MAX];
        int n=snprintf(path,sizeof(path),"%s/" SLAVES "/%s",
                       !strcmp(g->root,"/")?"":g->root,names[i^order]);
        if(n<0 || (size_t)n>=sizeof(path) || !realpath(path,resolved)) return false;
        size_t prefix=!strcmp(g->root,"/")?0:strlen(g->root);
        if(strncmp(resolved,g->root,prefix) || strncmp(resolved+prefix,"/sys/",5) ||
           strpbrk(resolved,"\r\n")) return false;
        int dir=openat(fd,path+prefix+1,READER|O_DIRECTORY);
        if(dir<0) return false;
        struct stat a,b;
        bool same=!fstat(dir,&a) && !fstatat(fd,resolved+prefix+1,&b,AT_SYMLINK_NOFOLLOW) &&
                  a.st_dev==b.st_dev && a.st_ino==b.st_ino;
        char *seq=same?line(dir,"../diskseq",32):NULL;
        uint64_t value;
        if(close(dir) || !seq || !number(seq,&value) || (value!=ids[0] && value!=ids[1]))
            return false;
        seen|=(value==ids[0]?1u:2u);
        hash_text(&ctx,resolved,true);
        hash_text(&ctx,seq,i==0);
    }
    hex(&ctx,digest);
    return seen==3;
}

static char *word(char **p)
{
    char *t;
    do { t=strsep(p," \t"); } while(t && !*t);
    return t;
}

static bool anchor(int fd,uint64_t *start)
{
    char self[48];
    snprintf(self,sizeof(self),"proc/%ld/stat",SELF);
    used=0;
    char *s=line(fd,self,4096);
    uint64_t pid;
    if(!s || !number(word(&s),&pid) || pid!=(uint64_t)SELF || !s || s[0]!='(') return false;
    char *end=strrchr(s,')');
    if(!end || end[1]!=' ') return false;
    s=end+2;
    for(unsigned i=3;i<22;++i) if(!word(&s)) return false;
    return number(word(&s),start) && *start!=0;
}

static char *clock_now(int fd)
{
    char *s=line(fd,"proc/uptime",128);
    if(!s) return NULL;
    char *v=word(&s);
    if(!v) return NULL;
    size_t n=strspn(v,"0123456789");
    if(!n || n>18 || v[n]!='.' || strspn(v+n+1,"0123456789")!=2 || v[n+3]) return NULL;
    return v;
}

static bool spurious(const struct guard *g,uint64_t obs[3])
{
    const char *labels[]={"count","unhandled","last_unhandled"};
    struct bytes data=get(g->fd,g->spurious,512);
    if(!data.p || data.p[data.n-1]!='\n') return false;
    char *p=(char *)data.p;
    for(int i=0;i<3;++i){
        char *s=strsep(&p,"\n");
        if(!s) return false;
        char *tag=word(&s);
        if(!tag || strcmp(tag,labels[i]) || !number(word(&s),&obs[i])) return false;
        if(i==2){
            char *unit=word(&s);
            if(!unit || strcmp(unit,"ms")) return false;
        }
        if(word(&s)) return false;
    }
    return p && !*p;
}

struct response {
    char digest[65],*up;
    unsigned age[2];
    uint64_t obs[3];
};

static const char *observe(const struct guard *g,struct response *r)
{
    uint64_t ids[2];
    if(!pinned(g->fd,"usr/lib/revival/storage-protection.sh",STORAGE_PIN,0644) ||
       !storage(g->fd)) return "storage";
    if(!pinned(g->fd,"usr/sbin/revival-thermal",THERMAL_PIN,0755) ||
       !pinned(g->fd,"usr/libexec/revival/thermal/thermal-checkpoint.sh",CHECKPOINT_PIN,0755) ||
       !thermal(g)) return "thermal-maintenance";
    enum listener_result res=listener_check(g->fd,&g->listener);
    if(res!=LISTENER_OK) return res==CLIENTS_FAIL?"clients":"listener";
    if(!pinned(g->fd,"sys/kernel/notes",g->kernel,0)) return "kernel";
    used=0;
    char *link=line(g->fd,"sys/class/net/eth0/carrier",32);
    if(!link || strcmp(link,"1")) return "carrier";
    if(!members(g->fd,r->age,ids)) return "storage";
    if(!identity(g,ids,r->digest)) return "identity";
    if(health_after_identity(get(g->fd,MD"sync_action",128))!=REQUIRE_OBSERVATIONS)
        return "storage";
    used=0;
    r->up=clock_now(g->fd);
    if(!r->up) return "uptime";
    if(!spurious(g,r->obs)) return "spurious";
    return NULL;
}

static int channel(const struct guard *g)
{
    uint64_t start;
    if(!anchor(g->fd,&start)) return 1;
    unsigned expected=1;
    for(;;){
        char seq[16],prefix[64],out[257];
        size_t n=0;
        int c;
        while((c=fgetc(stdin))!='\n'){
            if(c==EOF) return !n && !ferror(stdin)?0:2;
            if(c<'0' || c>'9' || n>=sizeof(seq)-1) return 2;
            seq[n++]=(char)c;
        }
        seq[n]=0;
        uint64_t request;
        if(!number(seq,&request) || request!=expected || !expected) return 2;
        if(health_prefix(prefix,sizeof(prefix),expected,(uint64_t)SELF,start)<0) return 1;
        struct response r={0};
        const char *why=observe(g,&r);
        int len=why ? snprintf(out,sizeof(out),"%s%u fail=%s,1\n",prefix,expected,why)
            : snprintf(out,sizeof(out),"%s%u %s passed,good,%u passed,good,%u obs=%s,-,%" PRIu64
                ",%" PRIu64 ",%" PRIu64 "\n",prefix,expected,r.digest,r.age[0],r.age[1],
                r.up,r.obs[0],r.obs[1],r.obs[2]);
        if(len<=0 || (size_t)len>=sizeof(out) ||
           fwrite(out,1,(size_t)len,stdout)!=(size_t)len || fflush(stdout) || why) return 1;
        ++expected;
    }
}

int health_main(int argc,char **argv)
{
    uint64_t vector,limit;
    if(argc!=10 || strcmp(argv[0],"health") || !number(argv[4],&vector) ||
       vector>UINT32_MAX || !number(argv[9],&limit) || !limit || limit>1024 ||
       strlen(argv[3])!=64 || strspn(argv[3],"0123456789abcdef")!=64) return 2;
    struct guard g={.root=argv[1],.kernel=argv[3],
                    .listener={argv[5],argv[6],argv[7],argv[8],(unsigned)limit}};
    if(!strcmp(argv[2],"stable")) g.profile=STABLE;
    else return 2;
    snprintf(g.spurious,sizeof(g.spurious),"proc/irq/%s/spurious",argv[4]);
#ifdef HEALTH_FIXTURE
    char resolved[PATH_MAX];
    if(g.root[0]!='/' || !g.root[1] || !realpath(g.root,resolved) ||
       strcmp(g.root,resolved)) return 2;
#else
    if(strcmp(g.root,"/")) return 2;
#endif
    g.fd=open(g.root,READER|O_NOFOLLOW|O_DIRECTORY);
    if(g.fd<0) return 1;
#ifdef HEALTH_FIXTURE
    used=0;
    char *marker=line(g.fd,".health-fixture",64);
    if(!marker || strcmp(marker,"ETH06 health fixture")){ close(g.fd); return 1; }
#endif
    int rc=channel(&g);
    return close(g.fd) ? 1 : rc;
}

#ifndef HEALTH_EMBED
int main(int argc,char **argv)
{
    return health_main(argc-1,argv+1);
}
#endif
