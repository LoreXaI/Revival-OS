#define _GNU_SOURCE
#include <ctype.h>
#include <errno.h>
#include <fcntl.h>
#include <grp.h>
#include <jansson.h>
#include <linux/fs.h>
#include <openssl/crypto.h>
#include <openssl/sha.h>
#include <pwd.h>
#include <shadow.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/mman.h>
#include <sys/mount.h>
#include <sys/random.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <unistd.h>
#include "publication.h"
#include "share-policy.h"
#include "samba-lifecycle.h"

#define STATE "/var/lib/revival-state"
#define STORE STATE "/accounts"
#define RUN ACCOUNT_RUN
#define ACCESS "/usr/sbin/revival-access"
#define SAMBA "/usr/sbin/revival-smb-read-only"
#define SFTP_DATA "/usr/sbin/revival-sftp-data"
#include "native-ids.h"
#define LEGACY_USERS 32
#define USER_IDS "user-ids"
#define LAST_LEGACY_UID (MIN_NATIVE_UID + LEGACY_USERS - 1)
#define MAX_ACTIVE_GROUPS 16
#define FIRST_UID MIN_NATIVE_UID
#define FIRST_GID MANAGED_FIRST_GID
#define LAST_LEGACY_GID 3115
#define LEGACY_GROUPS (LAST_LEGACY_GID - FIRST_GID + 1)
#define GROUP_IDS "group-ids"
#define ADMIN "revival-admin"
#define LIMIT 8192
#define GROUP_STORE_LIMIT 16384

struct person {
    char name[25], hash[108];
    unsigned uid;
};
struct role_group {
    char name[25];
    unsigned gid;
    uint64_t membership;
    bool retired;
};
struct accounts {
    size_t users, groups;
    /* Keep historical rows intact, including tombstones. Only active
     * extensions occupy rows. Membership bits index rows, never UIDs. */
    struct person person[LEGACY_USERS + MAX_NATIVE_USERS];
    unsigned user_issued;
    char user_reserved[MAX_NATIVE_UID - LAST_LEGACY_UID][25];
    struct role_group group[LEGACY_GROUPS + MAX_ACTIVE_GROUPS];
    unsigned issued;
    char reserved[MANAGED_LAST_GID - LAST_LEGACY_GID][25];
    char revision[65], generation[33];
};

_Static_assert(LEGACY_USERS + MAX_NATIVE_USERS <= 64, "membership mask");

static const char *const paths[] = {"passwd", "group", "shadow"};
enum file_kind { PW, GR, SH };

static int fail(int status, const char *error)
{
    printf("{\"error\":\"%s\"}\n", error);
    return status;
}

static bool mode_owner(int fd, mode_t type, mode_t mode, size_t max)
{
    struct stat st;
    return fstat(fd,&st)==0 && (st.st_mode&S_IFMT)==type && (st.st_mode&07777)==mode &&
        st.st_uid==0 && st.st_gid==0 &&
        (type==S_IFDIR || (st.st_nlink==1 && st.st_size>=0 && (size_t)st.st_size<=max));
}

static int call(char *const argv[], int input, int output)
{
    pid_t pid=fork();
    if (pid<0) return -1;
    if (!pid) {
        int null=open("/dev/null",O_RDWR|O_CLOEXEC);
        if (null<0 || dup2(input>=0 ? input : null,STDIN_FILENO)<0 ||
            dup2(output>=0 ? output : null,STDOUT_FILENO)<0 || dup2(null,STDERR_FILENO)<0)
            _exit(127);
        char *const env[]={"PATH=/usr/sbin:/usr/bin:/sbin:/bin","LC_ALL=C",NULL};
        execve(argv[0],argv,env);
        _exit(127);
    }
    int status;
    while (waitpid(pid,&status,0)<0)
        if (errno!=EINTR) return -1;
    return WIFEXITED(status) ? WEXITSTATUS(status) : -1;
}

static int state_dir(bool write)
{
    char *const cmd[]={"/usr/sbin/revival-state","require",NULL};
    if (call(cmd,-1,-1)!=0) {
        errno=ENODEV;
        return -1;
    }
    int fd=open(STATE,O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
    if (fd>=0 && (!mode_owner(fd,S_IFDIR,0700,0) || (write && flock(fd,LOCK_EX|LOCK_NB)<0))) {
        int failure=errno;
        close(fd);
        errno=failure;
        return -1;
    }
    return fd;
}

static bool valid_name(const char *name)
{
    const char charset[]="abcdefghijklmnopqrstuvwxyz0123456789_-";
    return name && name[0]>='a' && name[0]<='z' && strlen(name)<=24 &&
        strspn(name,charset)==strlen(name) && strcmp(name,"root") && strcmp(name,"revival") &&
        strcmp(name,"nobody") && strcmp(name,"administrator") && strcmp(name,"guest");
}

static bool valid_hash(const char *hash)
{
    return !strcmp(hash,"!") || !strcmp(hash,"!!") ||
        (strlen(hash)==106 && !strncmp(hash,"$6$",3) && hash[19]=='$' &&
         strspn(hash+3,"0123456789abcdef")==16 &&
         strspn(hash+20,"./0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz")==86);
}

static int who(const struct accounts *db,const char *name)
{
    for (size_t i=0;i<db->users;i++)
        if (!strcmp(db->person[i].name,name)) return (int)i;
    return -1;
}

static bool user_reserved(const struct accounts *db,const char *name)
{
    if (who(db,name)>=0) return true;
    for (unsigned i=0;i<db->user_issued;i++)
        if (!strcmp(db->user_reserved[i],name)) return true;
    return false;
}

static size_t active_users(const struct accounts *db)
{
    size_t count=0;
    for (size_t i=0;i<db->users;i++)
        if (strcmp(db->person[i].hash,"!!")) count++;
    return count;
}

static int which_group(const struct accounts *db,const char *name)
{
    for (size_t i=0;i<db->groups;i++)
        if (!strcmp(db->group[i].name,name)) return (int)i;
    return -1;
}

static bool split(char *line,char **fields,size_t count)
{
    char *end=strchr(line,'\n');
    if (!end || end[1]) return false;
    *end=0;
    for (size_t i=0;i<count;i++) {
        if (!line) return false;
        fields[i]=strsep(&line,":");
    }
    return !line;
}

static bool digits(const char *s,unsigned expected)
{
    char value[20];
    snprintf(value,sizeof(value),"%u",expected);
    return !strcmp(s,value);
}

static bool read_passwd(FILE *fp,struct accounts *db)
{
    char line[256], *field[7];
    while (fgets(line,sizeof(line),fp)) {
        if (!split(line,field,7) || !valid_name(field[0]) || !strcmp(field[0],ADMIN) || who(db,field[0])>=0 || db->users>=LEGACY_USERS+MAX_NATIVE_USERS || strcmp(field[1],"x") ||
            strcmp(field[3],"65534") ||
            strcmp(field[4],"Revival account") || strcmp(field[5],"/") || strcmp(field[6],"/bin/false"))
            return false;
        unsigned long uid=strtoul(field[2],NULL,10);
        if (uid>MAX_NATIVE_UID || !digits(field[2],uid)) return false;
        if (db->users<LEGACY_USERS) {
            if (uid!=FIRST_UID+db->users) return false;
        } else if (uid<=db->person[db->users-1].uid) return false;
        db->person[db->users].uid=uid;
        strcpy(db->person[db->users++].name,field[0]);
    }
    return feof(fp);
}

static bool read_shadow(FILE *fp,struct accounts *db)
{
    char line[256], *field[9];
    for (size_t i=0;i<db->users;i++) {
        if (!fgets(line,sizeof(line),fp) || !split(line,field,9) ||
            strcmp(field[0],db->person[i].name) || !valid_hash(field[1]) ||
            strcmp(field[2],"1") || strcmp(field[3],"0") || strcmp(field[4],"99999") ||
            strcmp(field[5],"7") || *field[6] || *field[7] || *field[8])
            return false;
        if (i>=LEGACY_USERS && !strcmp(field[1],"!!")) return false;
        strcpy(db->person[i].hash,field[1]);
    }
    return fgetc(fp)==EOF && feof(fp) && active_users(db)<=MAX_NATIVE_USERS;
}

static bool read_group(FILE *fp,struct accounts *db)
{
    char line[1024], *field[4];
    unsigned next=FIRST_GID, active=0;
    db->groups=0;
    while (fgets(line,sizeof(line),fp)) {
        if (!split(line,field,4) || !valid_name(field[0]) ||
            (strcmp(field[1],"x") && strcmp(field[1],"!")) ||
            db->groups>=LEGACY_GROUPS+MAX_ACTIVE_GROUPS || which_group(db,field[0])>=0 ||
            (!db->groups && (strcmp(field[0],ADMIN) || strcmp(field[1],"x"))))
            return false;
        char *end;
        unsigned long gid=strtoul(field[2],&end,10);
        if (*end || gid<next || gid>MANAGED_LAST_GID ||
            (!db->groups && gid!=FIRST_GID) || !digits(field[2],(unsigned)gid))
            return false;
        next=(unsigned)gid+1;
        struct role_group *row=&db->group[db->groups++];
        strcpy(row->name,field[0]);
        row->gid=(unsigned)gid;
        row->retired=!strcmp(field[1],"!");
        if (row->retired && (*field[3] || gid>LAST_LEGACY_GID)) return false;
        if (!row->retired && ++active>MAX_ACTIVE_GROUPS) return false;
        if (*field[3]) {
            char *member;
            while ((member=strsep(&field[3],","))) {
                int user=who(db,member);
                if (user<0 || !strcmp(db->person[user].hash,"!!") ||
                    (row->membership & (UINT64_C(1)<<user)))
                    return false;
                row->membership|=UINT64_C(1)<<user;
            }
        }
    }
    return feof(fp) && db->groups>0;
}

static bool emit(FILE *fp,enum file_kind kind,const struct accounts *db,bool published)
{
    if (kind==GR) {
        for (size_t i=0;i<db->groups;i++) {
            const struct role_group *g=&db->group[i];
            if (published && g->retired) continue;
            fprintf(fp,"%s:%s:%u:",g->name,g->retired ? "!" : "x",g->gid);
            bool first=true;
            for (size_t j=0;j<db->users;j++)
                if (g->membership&(UINT64_C(1)<<j)) {
                    fprintf(fp,"%s%s",first ? "" : ",",db->person[j].name);
                    first=false;
                }
            fputc('\n',fp);
        }
    } else {
        for (size_t i=0;i<db->users;i++) {
            const struct person *u=&db->person[i];
            if ((published || i>=LEGACY_USERS) && !strcmp(u->hash,"!!")) continue;
            if (kind==PW)
                fprintf(fp,"%s:x:%u:65534:Revival account:/:/bin/false\n",u->name,u->uid);
            else
                fprintf(fp,"%s:%s:1:0:99999:7:::\n",u->name,u->hash);
        }
    }
    return !ferror(fp);
}

static bool revision(struct accounts *db)
{
    char *buffer=NULL;
    size_t size=0;
    FILE *fp=open_memstream(&buffer,&size);
    if (!fp) return false;
    bool ok=fprintf(fp,"%s\n",db->generation)>0 && emit(fp,PW,db,false) &&
        emit(fp,GR,db,false) && emit(fp,SH,db,false);
    if (fclose(fp)!=0) ok=false;
    unsigned char digest[SHA256_DIGEST_LENGTH];
    if (ok) {
        SHA256((unsigned char *)buffer,size,digest);
        for (size_t i=0;i<sizeof(digest);i++) snprintf(db->revision+2*i,3,"%02x",digest[i]);
    }
    if (buffer) explicit_bzero(buffer,size);
    free(buffer);
    return ok;
}

/* Old roots replace accounts/ as a unit. Keep permanent reservations beside
 * it, under the same state lock. Only live extended groups go into group.
 * The immutable legacy ceiling row prevents old roots allocating more names. */
static bool read_ids(FILE *fp,struct accounts *db,bool users)
{
    char line[64], *part[2];
    if (!fgets(line,sizeof(line),fp) || !split(line,part,2) ||
        strcmp(part[0],"v1")) return false;
    unsigned long count=strtoul(part[1],NULL,10);
    unsigned last=users ? LAST_LEGACY_UID : LAST_LEGACY_GID;
    unsigned limit=users ? MAX_NATIVE_UID : MANAGED_LAST_GID;
    char (*names)[25]=users ? db->user_reserved : db->reserved;
    if (!count || count>limit-last || !digits(part[1],count))
        return false;
    for (unsigned i=0;i<count;i++) {
        unsigned id=last+1+i;
        if (!fgets(line,sizeof(line),fp) || !split(line,part,2) ||
            !digits(part[0],id) || !valid_name(part[1]) || !strcmp(part[1],ADMIN)) return false;
        int idx=users ? who(db,part[1]) : which_group(db,part[1]);
        if (idx>=0 && (users ? db->person[idx].uid : db->group[idx].gid)!=id) return false;
        for (unsigned j=0;j<i;j++)
            if (!strcmp(names[j],part[1])) return false;
        strcpy(names[i],part[1]);
    }
    if (users) db->user_issued=count;
    else db->issued=count;
    return fgetc(fp)==EOF && feof(fp);
}

static bool load_registry(struct accounts *db,int state,bool users)
{
    int fd=openat(state,users ? USER_IDS : GROUP_IDS,O_RDONLY|O_NONBLOCK|O_NOFOLLOW|O_CLOEXEC);
    if (fd<0) return errno==ENOENT && (users ? db->users<=LEGACY_USERS :
        db->group[db->groups-1].gid<=LAST_LEGACY_GID);
    FILE *fp=mode_owner(fd,S_IFREG,0600,LIMIT) ? fdopen(fd,"r") : NULL;
    if (!fp) { close(fd); return false; }
    bool ok=read_ids(fp,db,users);
    if (fclose(fp) || !ok) return false;
    if (users) {
        if (db->users<LEGACY_USERS) return false;
        for (size_t i=LEGACY_USERS;i<db->users;i++) {
            const struct person *p=&db->person[i];
            unsigned pos=p->uid-LAST_LEGACY_UID-1;
            if (pos>=db->user_issued || strcmp(p->name,db->user_reserved[pos])) return false;
        }
        return true;
    }
    bool ceiling=false;
    for (size_t i=0;i<db->groups;i++) {
        const struct role_group *g=&db->group[i];
        if (g->gid==LAST_LEGACY_GID) ceiling=true;
        if (g->gid>LAST_LEGACY_GID &&
            (g->gid>LAST_LEGACY_GID+db->issued ||
             strcmp(g->name,db->reserved[g->gid-LAST_LEGACY_GID-1]))) return false;
    }
    return ceiling;
}

static bool load_ids(struct accounts *db,int state)
{
    return load_registry(db,state,false) && load_registry(db,state,true);
}

/* Durable before the account swap. A failed create may burn an ID but can
 * never publish an unreserved one. Existing reservations are never edited. */
static bool reserve_id(int state,const struct accounts *db,bool users)
{
    unsigned count=users ? db->user_issued : db->issued;
    unsigned last=users ? LAST_LEGACY_UID : LAST_LEGACY_GID;
    const char (*names)[25]=users ? db->user_reserved : db->reserved;
    char tmp[]=STATE "/.reserve-ids.XXXXXX";
    int fd=mkostemp(tmp,O_CLOEXEC);
    if (fd<0) return false;
    FILE *fp=fdopen(fd,"w");
    bool ok=false;
    if (fp) {
        fprintf(fp,"v1:%u\n",count);
        for (unsigned i=0;i<count;i++)
            fprintf(fp,"%u:%s\n",last+1+i,names[i]);
        ok=!ferror(fp) && fflush(fp)==0 && fsync(fd)==0;
        if (fclose(fp)) ok=false;
    } else close(fd);
    if (!ok || renameat(AT_FDCWD,tmp,state,users ? USER_IDS : GROUP_IDS)) {
        unlink(tmp);
        return false;
    }
    return fsync(state)==0;
}

static bool load(struct accounts *db,int state,bool *found)
{
    int root=openat(state,"accounts",O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
    if (root<0) {
        if (errno!=ENOENT) return false;
        *found=false;
        db->groups=1;
        db->group[0]=(struct role_group){.name=ADMIN,.gid=FIRST_GID};
        memset(db->generation,'0',32);
        return load_ids(db,state) && revision(db);
    }
    *found=true;
    bool ok=mode_owner(root,S_IFDIR,0700,0);
    int marker=ok ? openat(root,"generation",O_RDONLY|O_NOFOLLOW|O_CLOEXEC|O_NONBLOCK) : -1;
    ok=marker>=0 && mode_owner(marker,S_IFREG,0600,33) &&
        read(marker,db->generation,sizeof(db->generation))==(ssize_t)sizeof(db->generation) &&
        db->generation[32]=='\n' && strspn(db->generation,"0123456789abcdef")==32;
    if (marker>=0) close(marker);
    db->generation[32]=0;
    const enum file_kind order[]={PW,SH,GR};
    for (size_t i=0;ok && i<3;i++) {
        enum file_kind n=order[i];
        int fd=openat(root,paths[n],O_RDONLY|O_NONBLOCK|O_NOFOLLOW|O_CLOEXEC);
        FILE *fp=fd>=0 && mode_owner(fd,S_IFREG,0600,n==GR ? GROUP_STORE_LIMIT : LIMIT) ? fdopen(fd,"r") : NULL;
        if (!fp) {
            if (fd>=0) close(fd);
            ok=false;
        } else {
            ok=n==PW ? read_passwd(fp,db) : n==SH ? read_shadow(fp,db) : read_group(fp,db);
            fclose(fp);
        }
    }
    close(root);
    return ok && load_ids(db,state) && revision(db);
}

static bool store(struct accounts *db,int state,bool present)
{
    unsigned char nonce[16];
    if (getrandom(nonce,sizeof(nonce),0)!=sizeof(nonce)) return false;
    for (size_t i=0;i<sizeof(nonce);i++) snprintf(db->generation+2*i,3,"%02x",nonce[i]);
    char stage[]=STATE "/.accounts.XXXXXX";
    if (!mkdtemp(stage)) return false;
    int dir=open(stage,O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
    bool ok=dir>=0;
    for (enum file_kind kind=PW; ok && kind<=SH; kind++) {
        int fd=openat(dir,paths[kind],O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);
        FILE *fp=fd<0 ? NULL : fdopen(fd,"w");
        if (!fp) {
            if (fd>=0) close(fd);
            ok=false;
        } else {
            ok=emit(fp,kind,db,false) && fflush(fp)==0 && fsync(fd)==0;
            if (fclose(fp)!=0) ok=false;
        }
    }
    if (dir>=0) {
        int marker=ok ? openat(dir,"generation",O_WRONLY|O_CREAT|O_EXCL|O_CLOEXEC|O_NOFOLLOW,0600) : -1;
        ok=marker>=0 && dprintf(marker,"%s\n",db->generation)==33 && fsync(marker)==0;
        if (marker>=0 && close(marker)!=0) ok=false;
        if (fsync(dir)!=0) ok=false;
        close(dir);
    }
    bool swapped=ok && (present ?
        syscall(SYS_renameat2,AT_FDCWD,stage,state,"accounts",RENAME_EXCHANGE)==0 :
        renameat(AT_FDCWD,stage,state,"accounts")==0);
    if (!swapped || present) {
        dir=open(stage,O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
        if (dir>=0) {
            for (size_t i=0;i<3;i++) unlinkat(dir,paths[i],0);
            unlinkat(dir,"generation",0);
            close(dir);
        }
        rmdir(stage);
    }
    return swapped && fsync(state)==0 && revision(db);
}

static bool mount_option(const char *options, const char *expected)
{
    size_t length=strlen(expected);
    for (const char *item=options;item;) {
        size_t count=strcspn(item,",");
        if (count==length && !memcmp(item,expected,length)) return true;
        item=item[count] ? item+count+1 : NULL;
    }
    return false;
}

static int mounted(const char *path, bool require_ro)
{
    FILE *fp=fopen("/proc/self/mountinfo","re");
    if (!fp) return -1;
    char *line=NULL;
    size_t size=0;
    int count=0;
    while (getline(&line,&size,fp)>=0) {
        char *token=line;
        for (unsigned i=0;token && i<4;i++) (void)strsep(&token," ");
        const char *target=strsep(&token," ");
        if (!target || strcmp(target,path)) continue;
        const char *options=strsep(&token," ");
        if (require_ro && (!options || !mount_option(options,"ro") || !mount_option(options,"nosuid") ||
                           !mount_option(options,"nodev") || !mount_option(options,"noexec"))) {
            count=-1;
            break;
        }
        count++;
    }
    bool valid=!ferror(fp);
    free(line);
    fclose(fp);
    return valid ? count : -1;
}

static bool existing_bind(const char *target,const char *runtime,mode_t mode,int count)
{
    if (count==0) return true;
    if (count!=1) return false;
    int fd=open(runtime,O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);
    struct stat saved,seen;
    bool valid=fd>=0 && mode_owner(fd,S_IFREG,mode,4*LIMIT) && fstat(fd,&saved)==0 &&
        lstat(target,&seen)==0 && saved.st_dev==seen.st_dev && saved.st_ino==seen.st_ino;
    if (fd>=0) close(fd);
    return valid;
}

static bool identity_collisions(FILE *fp,enum file_kind kind,const struct accounts *db)
{
    for (;;) {
        if (kind==GR) {
            struct group *row=fgetgrent(fp);
            if (!row) break;
            for (size_t i=0;i<db->groups;i++)
                if (!strcasecmp(row->gr_name,db->group[i].name) || row->gr_gid==db->group[i].gid)
                    return false;
            for (unsigned i=0;i<db->issued;i++)
                if (!strcasecmp(row->gr_name,db->reserved[i]) || row->gr_gid==LAST_LEGACY_GID+1+i)
                    return false;
        } else {
            struct spwd *row=fgetspent(fp);
            if (!row) break;
            for (size_t i=0;i<db->users;i++)
                if (!strcasecmp(row->sp_namp,db->person[i].name))
                    return false;
            for (unsigned i=0;i<db->user_issued;i++)
                if (!strcasecmp(row->sp_namp,db->user_reserved[i]))
                    return false;
        }
    }
    return !ferror(fp) && fseek(fp,0,SEEK_SET)==0;
}

static bool copy_data(FILE *source,FILE *target)
{
    char buffer[2048];
    size_t size;
    while ((size=fread(buffer,1,sizeof(buffer),source))>0)
        if (fwrite(buffer,1,size,target)!=size)
            return false;
    return !ferror(source);
}

struct overlay {
    char path[32], base[64], runtime[64], temporary[64];
    mode_t mode;
    int count;
};

static bool prepare(enum file_kind kind,const struct accounts *db,struct overlay *overlay)
{
    const char *name=paths[kind];
    snprintf(overlay->path,sizeof(overlay->path),"/etc/%s",name);
    snprintf(overlay->base,sizeof(overlay->base),RUN "/base-%s",name);
    snprintf(overlay->runtime,sizeof(overlay->runtime),RUN "/%s",name);
    snprintf(overlay->temporary,sizeof(overlay->temporary),RUN "/.%s.XXXXXX",name);
    overlay->mode=kind==SH ? 0600 : 0644;
    overlay->count=mounted(overlay->path,true);
    if (!existing_bind(overlay->path,overlay->runtime,overlay->mode,overlay->count))
        return false;
    const char *source=overlay->count ? overlay->base : overlay->path;
    int fd=open(source,O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);
    FILE *base=fd>=0 && mode_owner(fd,S_IFREG,overlay->count ? 0600 : overlay->mode,3*LIMIT) ?
        fdopen(fd,"r") : NULL;
    if (!base) {
        if (fd>=0) close(fd);
        return false;
    }
    bool ok=identity_collisions(base,kind,db);
    if (ok && !overlay->count) {
        int saved=open(overlay->base,O_WRONLY|O_CREAT|O_TRUNC|O_NOFOLLOW|O_CLOEXEC,0600);
        FILE *copy=saved>=0 ? fdopen(saved,"w") : NULL;
        if (!copy) {
            if (saved>=0) close(saved);
            ok=false;
        } else {
            ok=copy_data(base,copy);
            if (fclose(copy)!=0) ok=false;
            if (fseek(base,0,SEEK_SET)!=0) ok=false;
        }
    }
    int stage=ok ? mkostemp(overlay->temporary,O_CLOEXEC) : -1;
    FILE *output=stage>=0 ? fdopen(stage,"w") : NULL;
    if (!output) {
        if (stage>=0) close(stage);
        ok=false;
    } else {
        ok=copy_data(base,output) && emit(output,kind,db,true) && fchmod(stage,overlay->mode)==0;
        if (fclose(output)!=0) ok=false;
    }
    fclose(base);
    return ok;
}

static bool bind_overlay(const struct overlay *file)
{
    if (file->count && umount2(file->path,0)!=0) return false;
    if (rename(file->temporary,file->runtime)!=0 ||
        mount(file->runtime,file->path,NULL,MS_BIND,NULL)!=0)
        return false;
    if (mount(NULL,file->path,NULL,MS_BIND|MS_REMOUNT|MS_RDONLY|MS_NOSUID|MS_NODEV|MS_NOEXEC,NULL)==0)
        return true;
    umount2(file->path,0);
    return false;
}

static bool effective_group(const struct accounts *db,const struct role_group *expected)
{
    struct group *group=getgrnam(expected->name);
    if (expected->retired) return group==NULL;
    if (!group || group->gr_gid!=expected->gid) return false;
    uint64_t membership=0;
    for (char **member=group->gr_mem;*member;member++) {
        int id=who(db,*member);
        if (id<0 || (membership&(UINT64_C(1)<<id))) return false;
        membership|=UINT64_C(1)<<id;
    }
    return membership==expected->membership;
}

static bool effective_accounts(const struct accounts *db)
{
    for (size_t i=0;i<db->groups;i++)
        if (!effective_group(db,&db->group[i])) return false;
    for (size_t i=0;i<db->users;i++) {
        const struct person *person=&db->person[i];
        struct passwd *passwd=getpwnam(person->name);
        struct spwd *shadow=getspnam(person->name);
        if (!strcmp(person->hash,"!!")) {
            if (passwd || shadow) return false;
            continue;
        }
        if (!passwd || passwd->pw_uid!=person->uid || passwd->pw_gid!=65534 ||
            strcmp(passwd->pw_passwd,"x") || strcmp(passwd->pw_shell,"/bin/false") || strcmp(passwd->pw_dir,"/") ||
            !shadow || strcmp(shadow->sp_pwdp,person->hash) || shadow->sp_lstchg!=1 ||
            shadow->sp_min!=0 || shadow->sp_max!=99999 || shadow->sp_warn!=7 ||
            shadow->sp_inact!=-1 || shadow->sp_expire!=-1)
            return false;
    }
    return true;
}

static bool file_digest(const char *target, const char *runtime, mode_t mode, char out[65])
{
    if (mounted(target,true)!=1 || !existing_bind(target,runtime,mode,1)) return false;
    int fd=open(target,O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);
    if (fd<0) return false;
    unsigned char bytes[4*LIMIT+1];
    ssize_t size=mode_owner(fd,S_IFREG,mode,4*LIMIT) ? read(fd,bytes,sizeof(bytes)) : -1;
    close(fd);
    if (size<=0 || size>(ssize_t)(4*LIMIT)) return false;
    unsigned char digest[SHA256_DIGEST_LENGTH];
    SHA256(bytes,(size_t)size,digest);
    explicit_bzero(bytes,(size_t)size);
    for (size_t i=0;i<sizeof(digest);i++) snprintf(out+2*i,3,"%02x",digest[i]);
    return true;
}

#define RECORD_BYTES 320
static int publication_record(const struct accounts *db,char record[RECORD_BYTES])
{
    char boot[38],passwd[65],group[65],shadow[65];
    int fd=open("/proc/sys/kernel/random/boot_id",O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
    if (fd<0) return -1;
    ssize_t size=read(fd,boot,sizeof(boot));
    close(fd);
    if (size!=37 || boot[36]!='\n' || strspn(boot,"0123456789abcdef-")!=36 ||
        !file_digest("/etc/passwd","/run/revival-smb/access-passwd",0644,passwd) ||
        !file_digest("/etc/group",RUN "/group",0644,group) ||
        !file_digest("/etc/shadow",RUN "/shadow",0600,shadow))
        return -1;
    boot[36]=0;
    return snprintf(record,RECORD_BYTES,"v1 %s %s %s %s %s\n",boot,db->revision,passwd,group,shadow);
}

static bool record_publication(const struct accounts *db,int dir)
{
    char record[RECORD_BYTES], temporary[]=RUN "/.publication.XXXXXX";
    int size=effective_accounts(db) ? publication_record(db,record) : -1;
    if (size<=0 || size>=(int)sizeof(record)) return false;
    int fd=mkostemp(temporary,O_CLOEXEC);
    if (fd<0) return false;
    bool okay=write(fd,record,(size_t)size)==size;
    if (close(fd)!=0) okay=false;
    if (okay) okay=renameat(AT_FDCWD,temporary,dir,ACCOUNT_RECEIPT)==0;
    if (!okay) unlink(temporary);
    return okay;
}

static bool check_publication(const struct accounts *db,int dir)
{
    char actual[RECORD_BYTES], expected[RECORD_BYTES];
    int size=publication_record(db,expected);
    if (size<=0 || size>=(int)sizeof(expected)) return false;
    int fd=openat(dir,ACCOUNT_RECEIPT,O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK);
    if (fd<0) return false;
    struct stat st;
    bool okay=publication_file(fd,&st) && st.st_size==size && read(fd,actual,sizeof(actual))==size &&
        !memcmp(actual,expected,(size_t)size);
    close(fd);
    return okay;
}

static bool publish(const struct accounts *db,bool present,int dir,int lock)
{
    bool ok=true;
    struct overlay groups={0},shadow={0};
    if (present)
        ok=prepare(GR,db,&groups) && prepare(SH,db,&shadow) &&
           bind_overlay(&groups) && bind_overlay(&shadow);
    if (ok) {
        int inherited=fcntl(lock,F_DUPFD,20);
        char descriptor[16];
        snprintf(descriptor,sizeof(descriptor),"%d",inherited);
        char *const command[]={ACCESS,"--native-project",descriptor,NULL};
        ok=inherited>=0 && call(command,-1,-1)==0;
        if (inherited>=0) close(inherited);
    }
    if (*groups.temporary) unlink(groups.temporary);
    if (*shadow.temporary) unlink(shadow.temporary);
    return ok && (!present || record_publication(db,dir));
}

static const char *field(json_t *body,const char *key)
{
    json_t *item=json_object_get(body,key);
    const char *value=json_string_value(item);
    return value && json_string_length(item)==strlen(value) ? value : NULL;
}

static bool password_valid(const char *password,bool initial)
{
    if (!password || strlen(password)>128 ||
        (initial ? strcmp(password,"admin")!=0 : strlen(password)<12)) return false;
    for (const char *p=password;*p;p++)
        if ((unsigned char)*p<32 || (unsigned char)*p>126) return false;
    return true;
}

static bool hash_with_salt(char out[108],const char *password,char salt[17])
{
    int input=memfd_create("revival-account-secret",MFD_CLOEXEC);
    int output=memfd_create("revival-shadow-hash",MFD_CLOEXEC);
    bool ok=false;
    if (input>=0 && output>=0 && dprintf(input,"%s\n",password)>0 && lseek(input,0,SEEK_SET)==0) {
        char *const command[]={"/bin/busybox","mkpasswd","-m","sha512","-S",salt,"-P","0",NULL};
        if (call(command,input,output)==0 && lseek(output,0,SEEK_SET)==0) {
            ssize_t size=read(output,out,108);
            if (size==107 && out[size-1]=='\n') {
                out[size-1]=0;
                ok=valid_hash(out);
            }
        }
    }
    if (input>=0) close(input);
    if (output>=0) close(output);
    return ok;
}

static bool hash_password(char out[108],const char *password)
{
    unsigned char random[8];
    char salt[17];
    if (getrandom(random,sizeof(random),0)!=sizeof(random)) return false;
    for (size_t i=0;i<sizeof(random);i++) snprintf(salt+2*i,3,"%02x",random[i]);
    return hash_with_salt(out,password,salt);
}

static int verify_smb_password(const struct accounts *db,const char *name,int directory)
{
    int user=valid_name(name) ? who(db,name) : -1;
    if (user<0 || db->person[user].hash[0]!='$') return 3;
    if (!check_publication(db,directory)) return 4;
    char password[130]={0}, digest[108]={0}, salt[17]={0};
    size_t size=fread(password,1,sizeof(password)-1,stdin);
    memcpy(salt,db->person[user].hash+3,sizeof(salt)-1);
    bool match=!ferror(stdin) && size==strlen(password) && password_valid(password,false) &&
        hash_with_salt(digest,password,salt) && CRYPTO_memcmp(digest,db->person[user].hash,106)==0;
    explicit_bzero(password,sizeof(password));
    explicit_bzero(digest,sizeof(digest));
    return match ? 0 : 3;
}

static int sync_smb_password(int state,json_t *request)
{
    int input=memfd_create("revival-linked-password",MFD_CLOEXEC);
    int inherited=fcntl(state,F_DUPFD,20);
    char descriptor[16];
    snprintf(descriptor,sizeof(descriptor),"%d",inherited);
    char *const command[]={SAMBA,"access-transaction","sync-native",descriptor,NULL};
    int result=input>=0 && inherited>=0 && json_dumpfd(request,input,JSON_COMPACT)==0 &&
        lseek(input,0,SEEK_SET)==0 ? call(command,input,-1) : 4;
    if (input>=0) close(input);
    if (inherited>=0) close(inherited);
    return result;
}

static bool group_samba_lock(int state, int *lifecycle)
{
    int directory = openat(state, "samba", O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (directory < 0)
        return errno == ENOENT;
    struct stat policy;
    bool present = fstatat(directory, "shares.json", &policy, AT_SYMLINK_NOFOLLOW) == 0;
    if (!present && errno == ENOENT)
        present = fstatat(directory, PRIVATE_SHARES_FILE, &policy, AT_SYMLINK_NOFOLLOW) == 0;
    int error = errno;
    close(directory);
    if (!present)
        return error == ENOENT;
    *lifecycle = samba_lifecycle_lock("/run/revival-smb");
    return *lifecycle >= 0;
}

static bool preflight_group_samba(int lifecycle, char mode[12])
{
    mode[0] = '\0';
    if (lifecycle < 0)
        return true;
    int output = memfd_create("revival-group-samba-mode", MFD_CLOEXEC);
    if (output < 0)
        return false;
    char descriptor[16];
    snprintf(descriptor, sizeof(descriptor), "%d", lifecycle);
    char *const query[] = {SAMBA, "config-preflight", descriptor, NULL};
    int result = call(query, -1, output);
    ssize_t length = pread(output, mode, 11, 0);
    close(output);
    if (result == 3) {
        mode[0] = '\0';
        return true;
    }
    if (result != 0 || length <= 0)
        return false;
    mode[length] = '\0';
    if (strcmp(mode, "read-only\n") && strcmp(mode, "read-write\n"))
        return false;
    mode[length - 1] = '\0';
    return true;
}

static bool restart_group_samba(int lifecycle, const char *mode)
{
    char descriptor[16];
    snprintf(descriptor, sizeof(descriptor), "%d", lifecycle);
    char *const start[] = {!strcmp(mode, "read-write") ? "/usr/sbin/revival-smb-read-write" : SAMBA,
        "start", descriptor, NULL};
    return call(start, -1, -1) == 0;
}

static unsigned eligible_admins(const struct accounts *db)
{
    unsigned total=0;
    for (size_t i=0;i<db->users;i++)
        if ((db->group[0].membership&(UINT64_C(1)<<i)) && db->person[i].hash[0]=='$')
            total++;
    return total;
}

static bool account_available(const struct accounts *db,const char *name,const char *probe)
{
    if (!strcmp(name,ADMIN) || user_reserved(db,name)) return false;
    setpwent();
    struct passwd *entry;
    bool available=true;
    while ((entry=getpwent()))
        if (!strcasecmp(entry->pw_name,name)) {
            available=false;
            break;
        }
    endpwent();
    if (!available) return false;
    char *const command[]={ACCESS,(char *)probe,(char *)name,NULL};
    return call(command,-1,-1)==1;
}

static int modify(struct accounts *db,const char *action,json_t *request,const char **error)
{
    *error="invalid_native_account_request";
    const char *name=field(request,"name");
    const char *expected=field(request,"revision");
    if (!valid_name(name) || !expected || !json_is_object(request)) return 2;
    if (strcmp(expected,db->revision)) {
        *error="revision_conflict";
        return 3;
    }
    size_t keys=json_object_size(request);
    int user=who(db,name),group=which_group(db,name);
    unsigned admins=eligible_admins(db);
    if (!strcmp(action,"account-create") && keys==2) {
        unsigned uid=db->users<LEGACY_USERS ? FIRST_UID+db->users :
            LAST_LEGACY_UID+1+db->user_issued;
        if (active_users(db)>=MAX_NATIVE_USERS || uid>MAX_NATIVE_UID) {
            *error="account_limit";
            return 3;
        }
        if (!account_available(db,name,"--legacy-reserved") || getpwuid(uid)) {
            *error="identity_conflict";
            return 3;
        }
        struct person *row=&db->person[db->users++];
        strcpy(row->name,name);
        row->uid=uid;
        if (uid>LAST_LEGACY_UID) strcpy(db->user_reserved[db->user_issued++],name);
        strcpy(row->hash,"!");
    } else if ((!strcmp(action,"account-lock") || !strcmp(action,"account-remove")) && keys==2) {
        if (user<0 || !strcmp(db->person[user].hash,"!!")) return 2;
        bool retired=!strcmp(action,"account-remove");
        strcpy(db->person[user].hash,retired ? "!!" : "!");
        if (retired)
            for (size_t i=0;i<db->groups;i++) db->group[i].membership &= ~(UINT64_C(1)<<user);
    } else if (!strcmp(action,"account-password") && keys==3) {
        if (user<0 || !strcmp(db->person[user].hash,"!!")) return 2;
        if (!password_valid(field(request,"password"),false)) return 2;
    } else if (!strcmp(action,"group-create") && keys==2) {
        unsigned gid=db->group[db->groups-1].gid+1;
        if (db->issued) gid=LAST_LEGACY_GID+db->issued+1;
        size_t active=0;
        for (size_t i=0;i<db->groups;i++) active+=!db->group[i].retired;
        if (active>=MAX_ACTIVE_GROUPS || gid>MANAGED_LAST_GID) {
            *error="group_limit";
            return 3;
        }
        for (unsigned i=0;i<db->issued;i++)
            if (!strcmp(name,db->reserved[i])) {
                *error="identity_conflict";
                return 3;
            }
        if (group>=0 || getgrnam(name) || getgrgid(gid)) {
            *error="identity_conflict";
            return 3;
        }
        struct role_group *g=&db->group[db->groups++];
        strcpy(g->name,name);
        g->gid=gid;
        if (gid>LAST_LEGACY_GID) strcpy(db->reserved[db->issued++],name);
    } else if (!strcmp(action,"group-remove") && keys==2) {
        if (group<=0 || db->group[group].retired) return 2;
        if (db->group[group].gid>LAST_LEGACY_GID) {
            db->groups--;
            memmove(&db->group[group],&db->group[group+1],
                    (db->groups-group)*sizeof(db->group[0]));
            db->group[db->groups]=(struct role_group){0};
        } else {
            db->group[group].retired=true;
            db->group[group].membership=0;
        }
    } else if (!strcmp(action,"group-members") && keys==3) {
        json_t *members=json_object_get(request,"members");
        if (group<0 || db->group[group].retired || !json_is_array(members) || json_array_size(members)>MAX_NATIVE_USERS) return 2;
        uint64_t mask=0;
        size_t index;
        json_t *item;
        json_array_foreach(members,index,item) {
            const char *member=json_string_value(item);
            int id=member && json_string_length(item)==strlen(member) ? who(db,member) : -1;
            if (id<0 || !strcmp(db->person[id].hash,"!!") || (mask&(UINT64_C(1)<<id))) return 2;
            mask|=UINT64_C(1)<<id;
        }
        db->group[group].membership=mask;
    } else return 2;
    if (admins>0 && eligible_admins(db)==0) {
        *error="last_admin";
        return 3;
    }
    return 0;
}

static int report(const struct accounts *db,bool initialized,bool published)
{
    json_t *users=json_array(),*groups=json_array();
    for (size_t i=0;i<db->users;i++) {
        if (!strcmp(db->person[i].hash,"!!")) continue;
        json_array_append_new(users,json_pack("{s:s,s:i,s:i,s:b}", "name",db->person[i].name,
            "uid",(int)db->person[i].uid,"gid",65534,"password_configured",db->person[i].hash[0]=='$'));
    }
    for (size_t i=0;i<db->groups;i++) {
        if (db->group[i].retired) continue;
        json_t *members=json_array();
        for (size_t j=0;j<db->users;j++)
            if (db->group[i].membership&(UINT64_C(1)<<j)) json_array_append_new(members,json_string(db->person[j].name));
        json_array_append_new(groups,json_pack("{s:s,s:i,s:o}",
            "name",db->group[i].name,"gid",(int)db->group[i].gid,"members",members));
    }
    json_auto_t *view=json_pack("{s:i,s:s,s:o,s:o,s:b,s:b}","schema",1,"revision",db->revision,
        "users",users,"groups",groups,"initialized",initialized,"published",published);
    return view && json_dumpf(view,stdout,JSON_COMPACT)==0 && fputc('\n',stdout)!=EOF ? 0 : 4;
}

int main(int argc,char **argv)
{
    if (geteuid()!=0) return fail(4,"requires_root");
    const struct rlimit no_core={0,0};
    if (setrlimit(RLIMIT_CORE,&no_core)!=0) return fail(4,"core_limit");
    umask(077);
    const char *action=argc>1 ? argv[1] : "";
    bool reserved=argc==3 && !strcmp(action,"--reserved");
    bool record=argc==3 && !strcmp(action,"--record-published");
    bool verify=argc==3 && !strcmp(action,"--verify-smb");
    bool delegated=argc==3 && !strcmp(action,"--commit-smb-password");
    bool append=!strcmp(action,"--append-passwd");
    bool boot=!strcmp(action,"boot");
    bool view=!strcmp(action,"get");
    bool check_admin=!strcmp(action,"--published-admin");
    bool check=check_admin || !strcmp(action,"--published");
    bool bootstrap=!strcmp(action,"--initial-web-admin");
    bool migration=!strcmp(action,"--migrate-web-admin");
    bool writes=!reserved && !record && !verify && !append && !boot && !view && !check;
    if (argc!=2 && !reserved && !record && !verify && !delegated && !(migration && argc==3))
        return fail(2,"invalid_action");
    if (!initial_mount_namespace()) return fail(4,"initial_mount_namespace_required");
    int state=state_dir((writes && !delegated) || boot);
    int delegated_state=state>=0 && delegated ? account_state_delegate(state,argv[2]) : -1;
    if (state<0 || (delegated && delegated_state<0))
        return boot && errno==ENODEV ? 0 : fail(4,"verified_state_or_lock_required");
    if (delegated) action="account-password";

    int dir=-1,lock=-1;
    if (boot || check || record || verify) {
        dir=publication_dir(boot);
        if (dir>=0) lock=record ? projection_delegate(dir,argv[2]) : publication_lock(dir,boot);
        if (lock<0) return fail(4,"publication_lock_unavailable");
    }

    struct accounts db={0};
    bool present=false;
    if (!load(&db,state,&present)) return fail(4,"invalid_native_accounts");
    if (reserved) return user_reserved(&db,argv[2]) ? 0 : 1;
    if (verify) return present ? verify_smb_password(&db,argv[2],dir) : 3;
    if (append) return emit(stdout,PW,&db,true) && fflush(stdout)==0 ? 0 : 4;
    if (check) {
        if (!present || !check_publication(&db,dir)) return fail(4,"native_publication_unavailable");
        if (check_admin && !eligible_admins(&db)) return fail(3,"native_admin_unavailable");
        puts(db.revision);
        return 0;
    }
    if (record)
        return invalidate_publication(dir) && (!present || record_publication(&db,dir)) ? 0 : 4;
    if (boot)
        return invalidate_publication(dir) && publish(&db,present,dir,lock) ? 0 : fail(4,"native_projection_failed");
    if (view) {
        dir=publication_dir(false);
        if (dir>=0) lock=publication_lock(dir,false);
        return report(&db,present,present && lock>=0 && check_publication(&db,dir));
    }

    char previous[65];
    strcpy(previous,db.revision);
    if (bootstrap || migration) {
        const char *name=migration && argc==3 ? argv[2] : "admin";
        const char *probe=migration ? "--migration-reserved" : "--bootstrap-reserved";
        if (present || !valid_name(name) || getpwuid(FIRST_UID) || !account_available(&db,name,probe))
            return fail(3,"initial_admin_unavailable");
        strcpy(db.person[0].name,name);
        bool hashed;
        if (migration && argc==3) {
            char secret[130]={0};
            size_t length=fread(secret,1,sizeof(secret),stdin);
            bool valid=length>0 && length<sizeof(secret) && secret[length-1]=='\n' &&
                !memchr(secret,0,length) && !ferror(stdin);
            if (valid) secret[length-1]=0;
            hashed=valid && password_valid(secret,false) && hash_password(db.person[0].hash,secret);
            explicit_bzero(secret,sizeof(secret));
        } else {
            hashed=hash_password(db.person[0].hash,"admin");
        }
        if (!hashed) return fail(4,"initial_admin_unavailable");
        db.person[0].uid=FIRST_UID;
        db.users=1;
        db.group[0].membership=1;
    } else {
        char payload[3073];
        size_t size=fread(payload,1,sizeof(payload),stdin);
        json_auto_t *request=!ferror(stdin) && size>0 && size<sizeof(payload) ?
            json_loadb(payload,size,JSON_REJECT_DUPLICATES,NULL) : NULL;
        explicit_bzero(payload,sizeof(payload));
        const char *error;
        int result=modify(&db,action,request,&error);
        if (result!=0)
            return fail(result,error);
        bool password_change=!strcmp(action,"account-password");
        if (!delegated && (password_change || !strcmp(action,"account-lock") || !strcmp(action,"account-remove"))) {
            char *const lookup[]={ACCESS,"--is-linked",(char *)field(request,"name"),NULL};
            int linked=call(lookup,-1,-1);
            if (linked==0 && !password_change) return fail(3,"samba_link_must_be_revoked");
            if (linked==0) {
                int result=sync_smb_password(state,request);
                if (result==SAMBA_RESTART_UNAVAILABLE) return fail(4,"samba_restart_unavailable");
                if (result!=0) return fail(4,"linked_password_unconfirmed");
                db=(struct accounts){0};
                if (!load(&db,state,&present)) return fail(4,"invalid_native_accounts");
                dir=publication_dir(false);
                lock=dir>=0 ? publication_lock(dir,false) : -1;
                return report(&db,present,present && lock>=0 && check_publication(&db,dir));
            }
            if (linked!=1) return fail(4,"samba_links_unavailable");
        }
        if (delegated) {
            char *const lookup[]={ACCESS,"--pending-link",(char *)field(request,"name"),NULL};
            if (call(lookup,-1,-1)!=0) return fail(4,"pending_samba_link_required");
        }
        if (password_change && !hash_password(db.person[who(&db,field(request,"name"))].hash,field(request,"password")))
            return fail(4,"password_hash_unavailable");
    }
    if (!revision(&db)) return fail(4,"revision_unavailable");
    if (!strcmp(action,"group-create") && db.group[db.groups-1].gid>LAST_LEGACY_GID &&
        !reserve_id(state,&db,false)) return fail(4,"group_reservation_unconfirmed");
    if (!strcmp(action,"account-create") && db.users>LEGACY_USERS &&
        !reserve_id(state,&db,true)) return fail(4,"user_reservation_unconfirmed");
    bool changed = strcmp(previous, db.revision) != 0;
    int smb_lifecycle = -1;
    if (changed && (!strcmp(action, "group-members") || !strcmp(action, "group-remove")) &&
        !group_samba_lock(state, &smb_lifecycle))
        return fail(4, "samba_lifecycle_busy");
    char smb_mode[12] = "";
    if (!preflight_group_samba(smb_lifecycle, smb_mode))
        return fail(4, "samba_restart_unavailable");
    bool refresh_sftp = changed && access(SFTP_DATA,X_OK)==0 &&
        access(STATE "/sftp-access.json",F_OK)==0;
    if (refresh_sftp) {
        char *const stop[]={SFTP_DATA,"stop",NULL};
        if (call(stop,-1,-1)!=0) return fail(4,"sftp_stop_unconfirmed");
    }
    dir=publication_dir(true);
    lock=dir>=0 ? publication_lock(dir,true) : -1;
    if (lock<0) return fail(4,"publication_lock_unavailable");
    if (!changed) return report(&db,present,present && check_publication(&db,dir));
    if (!present && (getgrnam(ADMIN) || getgrgid(FIRST_GID)))
        return fail(3,"reserved_admin_group_conflict");
    /* Samba authorizes a live connection with the groups it had when opened.
     * Discard those sessions before changing any published group membership. */
    if (*smb_mode) {
        char descriptor[16];
        snprintf(descriptor, sizeof(descriptor), "%d", smb_lifecycle);
        char *const stop[] = {SAMBA, "stop", descriptor, NULL};
        if (call(stop, -1, -1) != 0)
            return fail(4, "samba_stop_unconfirmed");
    }
    if (!invalidate_publication(dir)) return fail(4,"native_publication_unavailable");
    if (!store(&db,state,present)) return fail(4,"native_persistence_unconfirmed");
    if (!publish(&db,true,dir,lock)) return fail(4,"native_projection_failed_restart_required");
    if (*smb_mode || refresh_sftp)
        close(lock);
    if (*smb_mode) {
        if (!restart_group_samba(smb_lifecycle, smb_mode))
            return fail(4, "samba_group_refresh_unconfirmed");
    }
    if (smb_lifecycle >= 0)
        close(smb_lifecycle);
    if (refresh_sftp) {
        int lease=fcntl(delegated ? delegated_state : state,F_DUPFD,3);
        if (lease<0) return fail(4,"sftp_refresh_unconfirmed");
        char number[24];
        snprintf(number,sizeof(number),"%d",lease);
        char *const start[]={SFTP_DATA,"resume-account",number,NULL};
        int result=call(start,-1,-1);
        close(lease);
        if (result!=0)
            return fail(4,"sftp_refresh_unconfirmed");
    }
    return report(&db,true,true);
}
