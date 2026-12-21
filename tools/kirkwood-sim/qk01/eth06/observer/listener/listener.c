#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
#define _FILE_OFFSET_BITS 64
#include "listener.h"
#include "listener_fd.h"
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#define PRIVATE_NAME "revival-lab-smb"
#define MANAGED_EXE "/usr/libexec/revival/samba-s1/smbd"
#define MAP_NEEDLE "/usr/lib/revival/samba-cesa/libgnutls.so.30"
#define SCOPE "/run/revival-idle."
enum { PID_LIMIT=4194304, MAX_ENTRIES=2048, MAX_LINES=4096, MAX_BYTES=1048576, CMD_MAX=1023 };
enum { OPEN_FILE=O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK };
struct master {
    uint64_t pid, start, inode;
    char name[16], exe[128];
};

static bool number(const char *s, size_t len, uint64_t *out)
{
    if (!len || len>20 || (len>1 && s[0]=='0'))
        return false;
    uint64_t n=0;
    for (size_t i=0; i<len; ++i) {
        unsigned d=(unsigned char)s[i]-(unsigned)'0';
        if (d>9 || n>(UINT64_MAX-d)/10)
            return false;
        n=n*10+d;
    }
    *out=n;
    return true;
}

static bool signature(const char *s, struct master *m)
{
    if (!s || strnlen(s,52)==52)
        return false;
    const char *one=strchr(s,':');
    const char *two=one ? strchr(one+1,':') : NULL;
    if (!two || !number(s,one-s,&m->pid) || m->pid<=1 || m->pid>PID_LIMIT ||
        !number(one+1,two-one-1,&m->start) || !m->start ||
        !number(two+1,strlen(two+1),&m->inode) || !m->inode)
        return false;
    memcpy(m->name,s,one-s);
    m->name[one-s]=0;
    return true;
}

static bool upper_hex(const char *s, size_t n)
{
    for (size_t i=0; i<n; ++i)
        if (!(s[i]>='0' && s[i]<='9') && !(s[i]>='A' && s[i]<='F'))
            return false;
    return true;
}

static bool parse_config(const struct listener_config *cfg, struct master m[2])
{
    if (!cfg || !cfg->fd_limit || cfg->fd_limit>LISTENER_FD_LIMIT ||
        !cfg->address_hex || strnlen(cfg->address_hex,9)!=8 ||
        !upper_hex(cfg->address_hex,8) || !cfg->scope ||
        strncmp(cfg->scope,SCOPE,sizeof SCOPE-1) ||
        !signature(cfg->prod,&m[0]) || !signature(cfg->listener,&m[1]) ||
        m[0].pid==m[1].pid || m[0].inode==m[1].inode)
        return false;
    const char *suffix=cfg->scope+sizeof SCOPE-1;
    if (strnlen(suffix,7)!=6 || strspn(suffix,
        "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ")!=6)
        return false;
    memcpy(m[0].exe,MANAGED_EXE,sizeof MANAGED_EXE);
    int n=snprintf(m[1].exe,sizeof m[1].exe,"%s/samba/" PRIVATE_NAME,cfg->scope);
    return n>0 && (size_t)n<sizeof m[1].exe;
}

/* One bounded snapshot of a short, canonical record. */
static bool text(int root, const char *file, char *buf, size_t cap)
{
    int fd=openat(root,file,OPEN_FILE);
    if (fd<0)
        return false;
    ssize_t n=read(fd,buf,cap);
    char extra;
    bool ok=n>0 && (size_t)n<cap && !memchr(buf,0,(size_t)n) &&
            read(fd,&extra,1)==0;
    if (close(fd) || !ok)
        return false;
    if (buf[n-1]=='\n')
        --n;
    buf[n]=0;
    return n>0 && !memchr(buf,'\n',(size_t)n);
}

static bool managed_pid(int root, const struct master *prod)
{
    char pid[32];
    return text(root,"run/revival-smb/managed.pid",pid,sizeof pid) &&
           !strcmp(pid,prod->name);
}

/* Header fields on Linux are not data. Every data row must supply a
 * complete local endpoint, state and inode. No inference from global counts. */
static bool tcp(int proc, const char *addr, const struct master m[2],
                bool ipv6, bool clients)
{
    int fd=openat(proc,ipv6 ? "net/tcp6" : "net/tcp",OPEN_FILE);
    if (fd<0)
        return ipv6 && errno==ENOENT;
    FILE *stream=fdopen(fd,"r");
    if (!stream) {
        close(fd);
        return false;
    }
    char row[1024];
    unsigned count[2]={0,0};
    size_t width=ipv6 ? 32 : 8, bytes=0;
    bool ok=false;
    for (unsigned i=0; i<=MAX_LINES; ++i) {
        if (!fgets(row,sizeof row,stream)) {
            ok=feof(stream) && !ferror(stream) && i>0 &&
               (ipv6 || (count[0]==1 && count[1]==1));
            break;
        }
        size_t len=strlen(row);
        if (!len || row[len-1]!='\n' || (bytes+=len)>MAX_BYTES)
            break;
        char *save=NULL, *field=strtok_r(row," \t\n",&save);
        if (!field)
            break;
        if (!i && !strcmp(field,"sl")) {
            field=strtok_r(NULL," \t\n",&save);
            if (!field || strcmp(field,"local_address"))
                break;
            continue;
        }
        char *local=strtok_r(NULL," \t\n",&save);
        char *peer=strtok_r(NULL," \t\n",&save);
        char *state=strtok_r(NULL," \t\n",&save);
        if (!local || !peer || !state || strlen(local)!=width+5 ||
            !upper_hex(local,width) || local[width]!=':' ||
            !upper_hex(local+width+1,4) || strlen(state)!=2 || !upper_hex(state,2))
            break;
        const char *port=local+width+1;
        if (clients && !strcmp(port,"01BD") && !strcmp(state,"01"))
            break;
        for (int j=5; j<=10; ++j)
            field=strtok_r(NULL," \t\n",&save);
        uint64_t inode;
        if (!field || !number(field,strlen(field),&inode))
            break;
        if (!ipv6 && !memcmp(local,addr,8) && !strcmp(state,"0A") &&
            (!strcmp(port,"01BD") || !strcmp(port,"05A5"))) {
            unsigned k=!strcmp(port,"05A5");
            if (++count[k]!=1 || inode!=m[k].inode)
                break;
        }
    }
    return fclose(stream)==0 && ok;
}

static bool mapped(int pidfd)
{
    int fd=openat(pidfd,"maps",OPEN_FILE);
    if (fd<0)
        return false;
    FILE *stream=fdopen(fd,"r");
    if (!stream) {
        close(fd);
        return false;
    }
    char line[2048];
    size_t bytes=0;
    bool ok=false;
    for (unsigned i=0; i<MAX_LINES && fgets(line,sizeof line,stream); ++i) {
        size_t n=strlen(line);
        if (!n || line[n-1]!='\n' || (bytes+=n)>MAX_BYTES)
            break;
        if (strstr(line,MAP_NEEDLE)) {
            ok=true;
            break;
        }
    }
    return fclose(stream)==0 && ok;
}

static bool endpoint(int proc, const struct master *m, bool lab, unsigned limit)
{
    int dir=openat(proc,m->name,OPEN_FILE|O_DIRECTORY);
    if (dir<0)
        return false;
    char link[256], comm[64];
    ssize_t n=readlinkat(dir,"exe",link,sizeof link);
    bool ok=n>0 && (size_t)n==strlen(m->exe) && !memcmp(link,m->exe,(size_t)n);
    if (lab)
        ok=ok && text(dir,"comm",comm,sizeof comm) &&
           !strcmp(comm,PRIVATE_NAME) && mapped(dir);
    struct listener_fd_counts trace;
    if (ok)
        ok=listener_fd_check(proc,(uint32_t)m->pid,m->start,m->inode,limit,&trace)==0;
    return close(dir)==0 && ok;
}

static const char *leaf(const char *s)
{
    const char *slash=strrchr(s,'/');
    return slash ? slash+1 : s;
}

/* Model BusyBox pidof for the two fixed names only. Some Samba workers
 * rename themselves, so comm alone cannot establish group membership. */
static bool member(int dir, const char *pid, uint64_t id, const struct master m[2])
{
    char line[4096], exe[1024], args[CMD_MAX+1];
    if (!text(dir,"stat",line,sizeof line))
        return false;
    size_t len=strlen(pid);
    char *end=strrchr(line,')');
    if (!end || strncmp(line,pid,len) || strncmp(line+len," (",2) ||
        end<line+len+2 || end[1]!=' ')
        return false;
    char *comm=line+len+2;
    *end=0;
    char *field=end+2;
    uint64_t group=0, start=0;
    for (unsigned i=3;i<=22;i++) {
        char *space=strchr(field,' ');
        if (!space || field==space)
            return false;
        if ((i==5 && !number(field,space-field,&group)) ||
            (i==22 && !number(field,space-field,&start)))
            return false;
        field=space+1;
    }
    int fd=openat(dir,"cmdline",OPEN_FILE);
    if (fd<0)
        return false;
    ssize_t n=read(fd,args,sizeof args-1);
    if (close(fd) || n<0)
        return false;
    /* BusyBox 1.37.0 reads at most 1023 bytes. Reject ambiguous name
     * truncation at this boundary, but allow long unrelated arguments. */
    args[n]=0;
    size_t alen=strlen(args);
    if (n==(ssize_t)(sizeof args-1) && alen==(size_t)n)
        return false;
    const char *arg1=alen+1<(size_t)n ? args+alen+1 : "";
    if (!strcmp(comm,PRIVATE_NAME) && n==(ssize_t)(sizeof args-1) &&
        alen+1+strlen(arg1)==(size_t)n)
        return false;
    ssize_t size=readlinkat(dir,"exe",exe,sizeof exe);
    if (size<0 && errno==ENOENT && !n)
        size=0; /* idle kernel threads and zombies */
    if (size<0 || (size_t)size>=sizeof exe)
        return false;
    exe[size]=0;

    bool is_private=!strcmp(leaf(args),PRIVATE_NAME) ||
                    !strcmp(leaf(exe),PRIVATE_NAME) ||
                    (!strcmp(comm,PRIVATE_NAME) && !strcmp(leaf(arg1),PRIVATE_NAME));
    bool is_managed=!strcmp(comm,"smbd") ||
                    !strcmp(leaf(args),"smbd") || !strcmp(leaf(exe),"smbd");
    if ((is_private && group!=m[1].pid) || (is_managed && group==m[1].pid))
        return false;
    if (id==m[0].pid)
        return is_managed && !strcmp(exe,m[0].exe) && start==m[0].start;
    if (id==m[1].pid)
        return is_private && !strcmp(comm,PRIVATE_NAME) &&
               !strcmp(exe,m[1].exe) && start==m[1].start;
    return true;
}

static bool groups(int proc, const struct master m[2])
{
    int copy=openat(proc,".",OPEN_FILE|O_DIRECTORY);
    if (copy<0)
        return false;
    DIR *list=fdopendir(copy);
    if (!list) {
        close(copy);
        return false;
    }
    bool ok=false, seen[2]={false,false};
    for (unsigned i=0;i<MAX_ENTRIES;i++) {
        errno=0;
        const struct dirent *entry=readdir(list);
        if (!entry) {
            ok=!errno && seen[0] && seen[1];
            break;
        }
        const char *pid=entry->d_name;
        if (*pid<'0' || *pid>'9')
            continue;
        uint64_t id;
        if (!number(pid,strlen(pid),&id) || !id || id>PID_LIMIT)
            break;
        int dir=openat(proc,pid,OPEN_FILE|O_DIRECTORY);
        bool read_ok=dir>=0 && member(dir,pid,id,m);
        if (dir>=0 && close(dir))
            break;
        if (!read_ok) {
            struct stat st;
            if (id!=m[0].pid && id!=m[1].pid &&
                fstatat(proc,pid,&st,AT_SYMLINK_NOFOLLOW)<0 && errno==ENOENT)
                continue;
            break;
        }
        if (id==m[0].pid)
            seen[0]=true;
        if (id==m[1].pid)
            seen[1]=true;
    }
    return closedir(list)==0 && ok;
}

enum listener_result listener_check(int rootfd, const struct listener_config *cfg)
{
    struct master m[2];
    if (rootfd<0 || !parse_config(cfg,m) || !managed_pid(rootfd,&m[0]))
        return LISTENER_FAIL;
    int proc=openat(rootfd,"proc",OPEN_FILE|O_DIRECTORY);
    if (proc<0)
        return LISTENER_FAIL;
    enum listener_result rc=LISTENER_FAIL;
    if (tcp(proc,cfg->address_hex,m,false,false) &&
        endpoint(proc,&m[0],false,cfg->fd_limit) &&
        endpoint(proc,&m[1],true,cfg->fd_limit) &&
        groups(proc,m) && managed_pid(rootfd,&m[0])) {
        rc=CLIENTS_FAIL;
        if (tcp(proc,cfg->address_hex,m,false,true) &&
            tcp(proc,cfg->address_hex,m,true,true))
            rc=LISTENER_OK;
    }
    return close(proc) ? LISTENER_FAIL : rc;
}
