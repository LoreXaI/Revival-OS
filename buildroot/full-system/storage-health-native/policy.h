/* Included by health.c. Only accept the canonical two-partition layout.
 * The existing shell handles anything else, before the first ATA probe. */
#include <sys/ioctl.h>
#include <sys/sysmacros.h>
#include <sys/statvfs.h>

struct health_mount {
    unsigned seen;
    char id[32], dev[32];
    bool valid;
};
static struct health_mount system_root, state_root;

static bool mount_option(const char *options, const char *name)
{
    size_t n=strlen(name);
    for (const char *p=options; *p;) {
        size_t k=strcspn(p,",");
        if (n==k && !memcmp(name,p,n)) return true;
        p+=k;
        if (*p) p++;
    }
    return false;
}

/* Reuse the existing mountinfo walk. Never infer identity from a basename. */
static void policy_mount(char **v, int n)
{
    bool root=SAME(v[4],"/");
    if (!root && !SAME(v[4],STATE)) return;
    struct health_mount *m=root?&system_root:&state_root;
    m->seen++;
    int i=6;
    while (i<n && !SAME(v[i],"-")) i++;
    m->valid=i+3<n && SAME(v[3],"/") && SAME(v[i+1],"ext4") &&
        digits(v[0]) && devnum(v[2]) &&
        format(m->id,sizeof(m->id),"%s",v[0]) && format(m->dev,sizeof(m->dev),"%s",v[2]) &&
        (root ? (mount_option(v[5],"ro") &&
            (mount_option(v[i+3],"noload") || mount_option(v[i+3],"norecovery"))) :
            (mount_option(v[5],"rw") && mount_option(v[5],"noexec") &&
             mount_option(v[5],"nosuid") && mount_option(v[5],"nodev")));
}

static bool bound_to(int fd, const struct health_mount *m)
{
    char path[64], linebuf[128], expected[64];
    if (!format(path,sizeof(path),"/proc/self/fdinfo/%d",fd) ||
        !format(expected,sizeof(expected),"mnt_id:\t%s\n",m->id)) return false;
    FILE *f=fopen(path,"re");
    if (!f) return false;
    bool ok=false;
    while (fgets(linebuf,sizeof(linebuf),f))
        if (SAME(linebuf,expected)) { ok=true; break; }
    fclose(f);
    return ok;
}

static bool match_device(dev_t dev,const struct health_mount *m)
{
    char mm[32];
    return format(mm,sizeof(mm),"%u:%u",major(dev),minor(dev)) && SAME(mm,m->dev);
}

struct policy_state {
    int fd;
    char disk[PATH_MAX], seq[32], dev[64], uuid[37];
};
static bool state_still_bound(const struct policy_state *s)
{
    struct stat a,b;
    struct statvfs fs;
    const unsigned long flags=ST_NODEV|ST_NOSUID|ST_NOEXEC;
    return fstat(s->fd,&a)==0 && a.st_uid==0 && (a.st_mode&07777)==0700 &&
        match_device(a.st_dev,&state_root) && lstat(STATE,&b)==0 &&
        b.st_dev==a.st_dev && b.st_ino==a.st_ino &&
        !fstatvfs(s->fd,&fs) && (fs.f_flag&(flags|ST_RDONLY))==flags &&
        equal(s->disk,"diskseq",s->seq);
}

struct policy_uuid { unsigned char len, uuid[16]; };
static bool state_identity(struct policy_state *s)
{
    char root[PATH_MAX],part[PATH_MAX],path[PATH_MAX],uuid[64],expected[64];
    struct stat st;
    struct policy_uuid u={0};
    if (system_root.seen!=1 || state_root.seen!=1 || !system_root.valid || !state_root.valid ||
        !format(path,sizeof(path),"/sys/dev/block/%s",system_root.dev) ||
        !realpath(path,root) || strncmp(root,"/sys/devices/",13) || !equal(root,"partition","1") || !equal(root,"dev",system_root.dev) ||
        !format(path,sizeof(path),"/sys/dev/block/%s",state_root.dev) ||
        !realpath(path,part) || !equal(part,"partition","2")) return false;
    *strrchr(root,'/')=0;
    if (!valid_name(base(root)) || !format(path,sizeof(path),"%s/%s2",root,base(root)) ||
        !SAME(path,part) || !equal(part,"dev",state_root.dev) ||
        !format(s->dev,sizeof(s->dev),"/dev/%s",base(part)) ||
        lstat(s->dev,&st) || !S_ISBLK(st.st_mode) || !match_device(st.st_rdev,&state_root) ||
        !format(s->disk,sizeof(s->disk),"%s",root) ||
        !ATTR(root,"diskseq",s->seq) || !digits(s->seq)) return false;
    int r=open("/",O_DIRECTORY|O_RDONLY|O_CLOEXEC);
    if (r<0) return false;
    bool ok=bound_to(r,&system_root);
    close(r);
    if (!ok) return false;
    s->fd=open(STATE,O_DIRECTORY|O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
    if (s->fd<0 || !bound_to(s->fd,&state_root) || !state_still_bound(s) ||
        ioctl(s->fd,_IOR(0x15,0,struct policy_uuid),&u) || u.len!=16) return false;
    int cfg=open("/etc/revival/state-uuid",O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK);
    if (cfg<0) return false;
    bool exact=read(cfg,uuid,sizeof(uuid))==37 && uuid[36]=='\n';
    close(cfg);
    if (!exact) return false;
    uuid[36]=0;
    /* FS_IOC_GETFSUUID binds the mounted superblock. Retain one independent
     * blkid check on p2, never enumerate devices or inspect a data member. */
    char *p=expected;
    for (int i=0;i<16;i++) {
        if (i==4 || i==6 || i==8 || i==10) *p++='-';
        p+=sprintf(p,"%02x",(unsigned)u.uuid[i]);
    }
    if (memcmp(uuid,expected,37)) return false;
    memcpy(s->uuid,expected,sizeof(s->uuid));
    return true;
}

/* Probe only p2, once, and only for a pair of well-formed inputs. */
static bool state_label(const struct policy_state *s)
{
    char expected[64],out[1024];
    if (!format(expected,sizeof(expected)," UUID=\"%s\"",s->uuid) ||
        run(LIST("blkid",(char *)s->dev),out,sizeof(out),true)) return false;
    char *p=strstr(out,expected);
    if (!p) return false;
    p+=strlen(expected);
    return !*p || *p==' ' || SAME(p,"\n");
}

struct policy_rule { const char *key; unsigned low, high; };
static bool policy_period(char *data, unsigned *minutes)
{
    static const struct policy_rule rules[]={
        {"smart_minutes",5,120},{"raid_monitor_seconds",10,300},
        {"capacity_warn_percent",50,99},{"capacity_check_minutes",1,60},
        {"kernel_check_minutes",1,60},{"smart_short_enabled",0,0},
        {"smart_short_weekday",1,7},{"smart_short_hour",0,23},
        {"smart_long_enabled",0,0},{"smart_long_day",1,28},{"smart_long_hour",0,23},
        {"raid_check_enabled",0,0},{"raid_check_day",1,28},{"raid_check_hour",0,23},
        {"cpu_busy_percent",10,95},{"network_busy_mib_s",1,64}
    };
    unsigned seen=0, value=0;
    while (data && *data) {
        char *row=strsep(&data,"\n"),*key=strsep(&row,"\t");
        unsigned i=0;
        while (i<COUNT(rules) && !SAME(key,rules[i].key)) i++;
        if (!row || i==COUNT(rules) || (seen&(1u<<i))) return false;
        seen|=1u<<i;
        if (!rules[i].high) {
            if (!SAME(row,"true") && !SAME(row,"false")) return false;
        } else {
            if (!digits(row) || strlen(row)>3 || (row[0]=='0' && row[1])) return false;
            unsigned n=(unsigned)integer(row);
            if (n<rules[i].low || n>rules[i].high || (!i && n%5)) return false;
            if (!i) value=n;
        }
    }
    if (seen!=(1u<<COUNT(rules))-1) return false;
    *minutes=value;
    return true;
}

static bool same_snapshot(const struct stat *a,const struct stat *b)
{
    return a->st_dev==b->st_dev && a->st_ino==b->st_ino && a->st_size==b->st_size &&
           a->st_ctim.tv_sec==b->st_ctim.tv_sec && a->st_ctim.tv_nsec==b->st_ctim.tv_nsec &&
           a->st_mtim.tv_sec==b->st_mtim.tv_sec && a->st_mtim.tv_nsec==b->st_mtim.tv_nsec;
}

struct policy_file { const char *name; struct stat snap; bool exists; };
static bool read_private(int dir,struct policy_file *f,char *buf,size_t cap)
{
    buf[0]=0;
    struct stat *a=&f->snap,b;
    if (fstatat(dir,f->name,a,AT_SYMLINK_NOFOLLOW)) return errno==ENOENT;
    f->exists=true;
    if (!S_ISREG(a->st_mode) || (a->st_mode&07777)!=0600 || a->st_uid || a->st_gid ||
        a->st_nlink!=1 || a->st_size<=0 || (size_t)a->st_size>=cap) return false;
    int fd=openat(dir,f->name,O_RDONLY|O_NONBLOCK|O_NOFOLLOW|O_CLOEXEC);
    if (fd<0) return false;
    bool ok=!fstat(fd,&b) && same_snapshot(a,&b) && bound_to(fd,&state_root) &&
        read(fd,buf,cap)==a->st_size && !memchr(buf,0,a->st_size);
    close(fd);
    if (ok) buf[a->st_size]=0;
    return ok;
}

static bool file_current(int dir,const struct policy_file *f)
{
    struct stat b;
    if (fstatat(dir,f->name,&b,AT_SYMLINK_NOFOLLOW)) return !f->exists && errno==ENOENT;
    return f->exists && same_snapshot(&f->snap,&b);
}

static bool read_policy(unsigned *minutes, char *standby)
{
    struct policy_state s={.fd=-1};
    struct policy_file m={.name="storage-maintenance"},t={.name="storage-standby"};
    char buf[1025],raw[5];
    unsigned n=30;
    bool ok=state_identity(&s) && read_private(s.fd,&m,buf,sizeof(buf)) &&
        (!m.exists || policy_period(buf,&n)) && read_private(s.fd,&t,raw,sizeof(raw));
    if (ok && t.exists) {
        ok=SAME(raw,"off\n") || SAME(raw,"30\n") || SAME(raw,"60\n") ||
           SAME(raw,"90\n") || SAME(raw,"120\n");
        if (ok) *strchr(raw,'\n')=0;
    }
    if (ok) {
        /* Recheck the sampled generation before returning it to this cycle. */
        if (!state_label(&s)) { close(s.fd); return false; }
        int dir=open(STATE,O_DIRECTORY|O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
        ok=dir>=0 && bound_to(dir,&state_root) && state_still_bound(&s) &&
            file_current(s.fd,&m) && file_current(s.fd,&t);
        if (dir>=0) close(dir);
    }
    if (s.fd>=0) close(s.fd);
    if (!ok || stopped) return false;
    *minutes=n;
    strcpy(standby,raw);
    return true;
}
