#define _GNU_SOURCE
#ifndef _FILE_OFFSET_BITS
#define _FILE_OFFSET_BITS 64
#endif
#include <ctype.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <jansson.h>
#include <limits.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/random.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <sys/sysmacros.h>
#include <unistd.h>
#include <time.h>
#include "../storage-bbl.h"
#ifdef SYS01_TEST
#include <signal.h>
#endif

#define MAX_DISKS 4
#define MAX_ARRAYS 8
#define MAX_VOLUMES 8
#define RUN "/run/revival-storage-protection"
#define STATE "/var/lib/revival-state"
#define ALERT "/run/revival-storage-events/active-alert"
#define PRIMARY "/srv/revival/data"
#define VOLUMES "/srv/revival/volumes/"
#define CACHE "/run/revival-storage-health/protection-input"
#define CAPACITY_CRITICAL 99

enum space_level { SPACE_UNKNOWN, SPACE_NORMAL, SPACE_LOW, SPACE_CRITICAL };

struct disk {
    unsigned long long seq;
    long long at, count, previous_at;
    int temp, bay, threshold, hits;
    bool spinning, fresh, hot, timeout_increased;
    char name[12], fw[16], health[16], identity[65];
};

struct array {
    char name[32], level[16], state[20], dev[24], action[16];
    int missing, remaining, failed_disks;
    unsigned members, disk_mask;
    bool mirror;
    struct bbl_result bbl;
    long long sequence;
    const char *availability;
};

struct volume {
    char mount[80], device[32], dev[24];
    const char *availability;
    unsigned mount_id;
    long long sequence;
    int use;
    enum space_level space, previous_space;
};

struct override {
    char id[65];
    int critical;
};

struct settings {
    bool shutdown;
    int critical;
    struct override overrides[MAX_DISKS];
};

struct alert {
    const char *code, *subject;
    int priority, bay;
    const struct volume *volume;
};

static const char *fixture="";
static long long now;
static const char *input_frame;
static long long input_stamp;
static bool input_expired;
static long long capacity_interval;
static int capacity_warning;
static struct disk disks[MAX_DISKS];
static struct array arrays[MAX_ARRAYS];
static struct volume volumes[MAX_VOLUMES];
static size_t disks_count, arrays_count, volumes_count;

static bool located(char *path, size_t size, const char *relative)
{
    int n=snprintf(path,size,"%s%s",fixture,relative);
    return n>=0 && (size_t)n<size;
}

static FILE *open_input(const char *relative)
{
    char path[PATH_MAX];
    if (!located(path,sizeof(path),relative))
        return NULL;
    int fd=open(path,O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK);
    if (fd<0)
        return NULL;
    FILE *stream=fdopen(fd,"r");
    if (!stream)
        close(fd);
    return stream;
}

static bool value(const char *relative,char *out,size_t size)
{
    FILE *file=open_input(relative);
    if (!file)
        return false;
    bool read_ok=fgets(out,size,file)!=NULL;
    fclose(file);
    if (!read_ok)
        return false;
    char *end=strchr(out,'\n');
    if (!end)
        return false;
    *end='\0';
    return true;
}

static bool exists(const char *relative)
{
    char path[PATH_MAX];
    struct stat status;
    return located(path,sizeof(path),relative) && lstat(path,&status)==0;
}

static long long numeric(const char *text)
{
    if (!*text || strspn(text,"0123456789")!=strlen(text))
        return -1;
    errno=0;
    long long n=strtoll(text,NULL,10);
    return errno ? -1 : n;
}

static long long read_number(const char *relative)
{
    char line[48];
    return value(relative,line,sizeof(line)) ? numeric(line) : -1;
}

static bool same(const char *a,const char *b)
{
    return strcmp(a,b)==0;
}

static bool hex_id(const char *id,size_t size)
{
    return strlen(id)==size && strspn(id,"0123456789abcdef")==size;
}

static bool safe_word(const char *word)
{
    return *word && strspn(word,"0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_-")==strlen(word);
}

static bool disk_name(const char *name)
{
    return strncmp(name,"sd",2)==0 && strlen(name)>=3 && strlen(name)<=5 &&
        strspn(name+2,"abcdefghijklmnopqrstuvwxyz")==strlen(name+2);
}

static bool valid_threshold(long long value)
{
    return value>=45 && value<=60;
}

/* The configuration adapter and evaluator use the same canonical record. */
static bool parse_policy(FILE *file, struct settings *out)
{
    char line[384], enabled[8], token[MAX_DISKS][72], extra;
    int critical;
    if (!file || !fgets(line,sizeof(line),file) || !strchr(line,'\n') || fgetc(file)!=EOF ||
        sscanf(line,"v1 %7s %d %71s %71s %71s %71s %c",enabled,&critical,
            token[0],token[1],token[2],token[3],&extra)!=6 ||
        !(same(enabled,"true") || same(enabled,"false")) || !valid_threshold(critical))
        return false;
    struct settings result={.shutdown=same(enabled,"true"),.critical=critical};
    for (size_t i=0;i<MAX_DISKS;i++) {
        if (same(token[i],"-"))
            continue;
        char *separator=strchr(token[i],':');
        if (!separator)
            return false;
        *separator='\0';
        long long override=numeric(separator+1);
        if (!hex_id(token[i],64) || !valid_threshold(override))
            return false;
        for (size_t j=0;j<i;j++)
            if (same(result.overrides[j].id,token[i]))
                return false;
        strcpy(result.overrides[i].id,token[i]);
        result.overrides[i].critical=(int)override;
    }
    *out=result;
    return true;
}

static struct settings read_policy(void)
{
    struct settings settings={.critical=55};
    FILE *file=open_input(STATE "/storage-protection");
    if (file) {
        struct stat st;
        if (fstat(fileno(file),&st)==0 && S_ISREG(st.st_mode) && st.st_uid==geteuid() &&
            (st.st_mode&0777)==0600 && st.st_nlink==1 && st.st_size<=384)
            parse_policy(file,&settings);
        fclose(file);
    }
    return settings;
}

static bool disk_identity(const char *name,unsigned long long seq)
{
    char relative[128], actual[PATH_MAX], path[PATH_MAX];
    snprintf(relative,sizeof(relative),"/sys/class/block/%s",name);
    if (!located(path,sizeof(path),relative) || !realpath(path,actual) ||
        strstr(actual,"/usb") || strstr(actual,"/virtual/"))
        return false;
    if (!*fixture && !strstr(actual,"/ata"))
        return false;
    snprintf(relative,sizeof(relative),"/sys/class/block/%s/diskseq",name);
    long long observed=read_number(relative);
    return observed>0 && (unsigned long long)observed==seq;
}

static bool selected_alert(struct alert *alert,int priority,const char *code,int bay,const char *subject)
{
    if (priority>alert->priority ||
        (priority==alert->priority && strcmp(subject,alert->subject)<0)) {
        *alert=(struct alert){.code=code,.subject=subject,.priority=priority,.bay=bay};
        return true;
    }
    return false;
}

static const char *severity(int priority)
{
    return priority>=60 ? "error" : priority>=25 ? "warning" : "info";
}

static void disk_observations(const struct settings *settings)
{
    if (!*input_frame)
        return;
    FILE *file=fmemopen((void *)input_frame,strlen(input_frame),"r");
    if (!file)
        return;
    char line[256];
    if (!fgets(line,sizeof(line),file)) {
        fclose(file);
        return;
    }
    line[strcspn(line,"\n")]='\0';
    long long published=input_stamp=numeric(line);
    if (published<0 || published>now || now-published>330) {
        input_expired=true;
        fclose(file);
        return;
    }
    while (disks_count<MAX_DISKS && fgets(line,sizeof(line),file)) {
        struct disk d={.count=-1,.previous_at=-1};
        char power[24], at[16], temp[8], bay[8], extra;
        if (sscanf(line,"%llu %11s %23s %15s %7s %15s %15s %7s %64s %c",
                &d.seq,d.name,power,at,temp,d.fw,d.health,bay,d.identity,&extra)!=9 ||
            !disk_name(d.name) || !safe_word(d.fw) || !safe_word(d.health) ||
            !(hex_id(d.identity,64) || same(d.identity,"-")) || !disk_identity(d.name,d.seq))
            continue;
        bool duplicate=false;
        for (size_t i=0;i<disks_count;i++)
            if (d.seq==disks[i].seq || same(d.name,disks[i].name))
                duplicate=true;
        if (duplicate)
            continue;
        d.at=numeric(at);
        long long temperature=numeric(temp), location=numeric(bay);
        d.temp=temperature>=1 && temperature<=100 ? (int)temperature : -1;
        d.bay=location>=1 && location<=4 ? (int)location : 0;
        d.spinning=same(power,"spinning");
        d.fresh=d.spinning && d.at>=0 && d.at<=published && now-d.at<=300;
        d.threshold=settings->critical;
        for (size_t i=0;i<MAX_DISKS;i++)
            if (same(d.identity,settings->overrides[i].id))
                d.threshold=settings->overrides[i].critical;
        char name[128];
        snprintf(name,sizeof(name),"/sys/class/block/%s/device/iotmo_cnt",d.name);
        d.count=read_number(name);
        disks[disks_count++]=d;
    }
    fclose(file);
}

static int nominal_tolerance(const struct array *array)
{
    if (same(array->level,"raid1"))
        return array->members>=2 ? (int)array->members-1 : -1;
    if (same(array->level,"raid0"))
        return 0;
    if (same(array->level,"raid5"))
        return 1;
    if (same(array->level,"raid6"))
        return 2;
    if (!same(array->level,"raid10"))
        return -1;
    char path[128];
    snprintf(path,sizeof(path),"/sys/class/block/%s/md/layout",array->name);
    long long layout=read_number(path);
    /* Only the near-only layout has a simple conservative minimum. */
    if (layout<0 || (layout>>8)!=1 || (layout&255)<2 || (layout&255)>(int)array->members)
        return -1;
    return (int)(layout&255)-1;
}

static void array_observations(void)
{
    char directory[PATH_MAX];
    if (!located(directory,sizeof(directory),"/sys/class/block"))
        return;
    DIR *folder=opendir(directory);
    if (!folder)
        return;
    struct dirent *entry;
    while ((entry=readdir(folder)) && arrays_count<MAX_ARRAYS) {
        if (strlen(entry->d_name)>=sizeof(arrays[0].name) || !safe_word(entry->d_name))
            continue;
        struct array a={.missing=-1,.remaining=-1,.availability="unmounted"};
        strcpy(a.name,entry->d_name);
        char path[128];
        snprintf(path,sizeof(path),"/sys/class/block/%s/md/level",a.name);
        if (!value(path,a.level,sizeof(a.level)) || !safe_word(a.level))
            continue;
        snprintf(path,sizeof(path),"/sys/class/block/%s/dev",a.name);
        if (!value(path,a.dev,sizeof(a.dev)) || strspn(a.dev,"0123456789:")!=strlen(a.dev))
            continue;
        snprintf(path,sizeof(path),"/sys/class/block/%s/md/array_state",a.name);
        if (!value(path,a.state,sizeof(a.state)) || !safe_word(a.state))
            strcpy(a.state,"unknown");
        snprintf(path,sizeof(path),"/sys/class/block/%s/md/sync_action",a.name);
        if (!value(path,a.action,sizeof(a.action)) || !safe_word(a.action))
            strcpy(a.action,"unknown");
        snprintf(path,sizeof(path),"/sys/class/block/%s/md/raid_disks",a.name);
        long long members=read_number(path);
        if (members>=1 && members<=MAX_ARRAYS)
            a.members=(unsigned)members;
        snprintf(path,sizeof(path),"/sys/class/block/%s/md/degraded",a.name);
        long long missing=read_number(path);
        if (missing>=0 && missing<=MAX_ARRAYS)
            a.missing=(int)missing;
        else if (same(a.level,"raid0") && !same(a.state,"inactive"))
            a.missing=0;
        int tolerance=nominal_tolerance(&a);
        if (tolerance>=0 && a.missing>=0)
            a.remaining=a.missing>=tolerance ? 0 : tolerance-a.missing;
        /* [UU] measures availability. A single known hole invalidates
         * whole-volume fault tolerance, even with no SMART failure. */
        if (same(a.level,"raid1") && a.members==2 && !a.missing) {
            char md[PATH_MAX];
            a.mirror=true;
            snprintf(path,sizeof(path),"/sys/class/block/%s/diskseq",a.name);
            a.sequence=read_number(path);
            int n=snprintf(md,sizeof(md),"%s/%s/md",directory,a.name);
            if (n>0 && (size_t)n<sizeof(md) && a.sequence>0)
                a.bbl=bbl_scan(md);
            if (n<=0 || (size_t)n>=sizeof(md) || a.sequence<=0 || read_number(path)!=a.sequence)
                a.bbl=(struct bbl_result){.status=BBL_UNKNOWN,.unknown=3};
            if (a.bbl.status!=BBL_CLEAR)
                a.remaining=a.bbl.status==BBL_UNKNOWN ? -1 : 0;
        }
        arrays[arrays_count++]=a;
    }
    closedir(folder);
}

static struct array *find_array(const char *device)
{
    for (size_t i=0;i<arrays_count;i++)
        if (same(arrays[i].dev,device))
            return &arrays[i];
    return NULL;
}

static bool volume_path(const char *path)
{
    if (same(path,PRIMARY))
        return true;
    if (strncmp(path,VOLUMES,strlen(VOLUMES))!=0)
        return false;
    const char *id=path+strlen(VOLUMES);
    return strlen(id)==36 && strspn(id,"0123456789abcdef-")==36;
}

static bool option(const char *options,const char *name)
{
    size_t n=strlen(name);
    for (const char *position=options; position; ) {
        if (strncmp(position,name,n)==0 && (position[n]=='\0' || position[n]==','))
            return true;
        position=strchr(position,',');
        if (position)
            position++;
    }
    return false;
}

static void add_offline(const char *path)
{
    if (volumes_count>=MAX_VOLUMES)
        return;
    for (size_t i=0;i<volumes_count;i++)
        if (same(volumes[i].mount,path))
            return;
    struct volume *v=&volumes[volumes_count++];
    snprintf(v->mount,sizeof(v->mount),"%s",path);
    v->availability="unmounted";
    v->use=-1;
}

static void volume_observations(void)
{
    FILE *file=open_input("/proc/self/mountinfo");
    char line[2048];
    if (file) {
        while (volumes_count<MAX_VOLUMES && fgets(line,sizeof(line),file)) {
            char device[24], root[64], mount[80], flags[128], super[128];
            unsigned mount_id;
            char *separator=strstr(line," - ext4 ");
            if (!separator || sscanf(line,"%u %*u %23s %63s %79s %127s",&mount_id,device,root,mount,flags)!=5 ||
                sscanf(separator," - ext4 %*s %127s",super)!=1 ||
                !same(root,"/") || !volume_path(mount))
                continue;
            struct volume *v=&volumes[volumes_count++];
            strcpy(v->mount,mount);
            strcpy(v->dev,device);
            v->mount_id=mount_id;
            v->availability=option(flags,"rw") && option(super,"rw") ? "read-write" : "read-only";
            v->use=-1;
            struct array *a=find_array(device);
            if (a) {
                strcpy(v->device,a->name);
                a->availability=v->availability;
            } else {
                char path[PATH_MAX], relative[64], resolved[PATH_MAX];
                snprintf(relative,sizeof(relative),"/sys/dev/block/%s",device);
                if (located(path,sizeof(path),relative) && realpath(path,resolved)) {
                    const char *name=strrchr(resolved,'/');
                    if (name && safe_word(name+1) && strlen(name+1)<sizeof(v->device))
                        strcpy(v->device,name+1);
                }
            }
        }
        fclose(file);
    }
    if (exists(STATE "/raid-startup"))
        add_offline(PRIMARY);
    char path[PATH_MAX];
    if (!located(path,sizeof(path),STATE "/storage-volumes"))
        return;
    DIR *registry=opendir(path);
    if (!registry)
        return;
    struct dirent *entry;
    while ((entry=readdir(registry)) && volumes_count<MAX_VOLUMES) {
        if (strlen(entry->d_name)!=36 || strspn(entry->d_name,"0123456789abcdef-")!=36)
            continue;
        char mount[80];
        snprintf(mount,sizeof(mount),VOLUMES "%.36s",entry->d_name);
        add_offline(mount);
    }
    closedir(registry);
}

static bool member_of(const struct disk *disk,const struct array *array)
{
    char relative[128], directory[PATH_MAX];
    snprintf(relative,sizeof(relative),"/sys/class/block/%.31s/slaves",array->name);
    if (!located(directory,sizeof(directory),relative))
        return false;
    DIR *folder=opendir(directory);
    if (!folder)
        return false;
    struct dirent *entry;
    bool member=false;
    size_t prefix=strlen(disk->name);
    while ((entry=readdir(folder))) {
        const char *name=entry->d_name;
        if (!strncmp(name,disk->name,prefix) &&
            (!name[prefix] || (name[prefix]>='1' && name[prefix]<='9' &&
                 strspn(name+prefix,"0123456789")==strlen(name+prefix)))) {
            member=true;
            break;
        }
    }
    closedir(folder);
    return member;
}

static bool publish(const char *relative,const char *buffer,mode_t mode)
{
    char path[PATH_MAX], temp[PATH_MAX];
    if (!located(path,sizeof(path),relative))
        return false;
    int n=snprintf(temp,sizeof(temp),"%s.XXXXXX",path);
    if (n<0 || (size_t)n>=sizeof(temp))
        return false;
    int fd=mkstemp(temp);
    if (fd<0)
        return false;
    size_t length=strlen(buffer);
    bool okay=write(fd,buffer,length)==(ssize_t)length && fchmod(fd,mode)==0;
    int closed=close(fd);
    if (okay && closed==0 && rename(temp,path)==0)
        return true;
    unlink(temp);
    return false;
}

static bool remove_runtime(const char *relative)
{
    char path[PATH_MAX];
    return located(path,sizeof(path),relative) && (unlink(path)==0 || errno==ENOENT);
}

static bool directory_ready(const char *relative)
{
    char path[PATH_MAX];
    struct stat st;
    if (!located(path,sizeof(path),relative))
        return false;
    if (mkdir(path,0755)==0) {
        if (chmod(path,0755)<0)
            return false;
    } else if (errno!=EEXIST) {
        return false;
    }
    return lstat(path,&st)==0 && S_ISDIR(st.st_mode) && st.st_uid==geteuid() && (st.st_mode&07777)==0755;
}

static void disk_history(struct disk *disk,json_t *previous)
{
    const char *identity=json_string_value(json_object_get(previous,"identity"));
    if (!identity || !same(identity,disk->identity) ||
        json_integer_value(json_object_get(previous,"threshold"))!=disk->threshold)
        return;
    disk->previous_at=json_integer_value(json_object_get(previous,"at"));
    disk->hits=(int)json_integer_value(json_object_get(previous,"hits"));
    disk->hot=json_is_true(json_object_get(previous,"hot"));
    long long previous_count=json_integer_value(json_object_get(previous,"count"));
    disk->timeout_increased=disk->count>=0 && previous_count>=0 &&
        (disk->count>previous_count || (disk->count==previous_count &&
        json_is_true(json_object_get(previous,"timeouts"))));
}

static bool observe_heat(struct disk *disk)
{
    if (!disk->fresh || disk->temp<0)
        return false;
    if (disk->previous_at>disk->at)
        return false;
    if (disk->temp>=disk->threshold-5)
        disk->hot=true;
    else if (disk->temp<=disk->threshold-8)
        disk->hot=false;
    if (disk->temp<disk->threshold) {
        disk->hits=0;
        return false;
    }
    if (!disk->hits || disk->at-disk->previous_at>600) {
        disk->hits=1;
        disk->previous_at=disk->at;
    } else {
        const int interval=disk->temp>=disk->threshold+5 ? 30 : 60;
        if (disk->at-disk->previous_at>=interval) {
            disk->hits=2;
            disk->previous_at=disk->at;
        }
    }
    return disk->hits>=2 && now-disk->at<=90;
}

static void remember_disk(json_t *history,const struct disk *disk,const char *key)
{
    json_object_set_new(history,key,json_pack("{s:s,s:s,s:s,s:s,s:i,s:i,s:I,s:i,s:b,s:I,s:b}",
        "identity",disk->identity,"device",disk->name,"firmware",disk->fw,"health",disk->health,"bay",disk->bay,
        "threshold",disk->threshold,"at",(json_int_t)disk->previous_at,
        "hits",disk->hits,"hot",disk->hot,"count",(json_int_t)disk->count,"timeouts",disk->timeout_increased));
}

static void retain_disk_warnings(json_t *previous)
{
    const char *key;
    json_t *record;
    json_object_foreach(previous,key,record) {
        if (disks_count>=MAX_DISKS)
            break;
        bool hot=json_is_true(json_object_get(record,"hot"));
        const char *fw=json_string_value(json_object_get(record,"firmware"));
        const char *health=json_string_value(json_object_get(record,"health"));
        if (!hot && !(fw && same(fw,"failed")) && !(health &&
            (same(health,"critical") || same(health,"degrading") || same(health,"attention"))))
            continue;
        long long sequence=numeric(key);
        const char *name=json_string_value(json_object_get(record,"device"));
        const char *identity=json_string_value(json_object_get(record,"identity"));
        if (sequence<=0 || !name || !identity || !disk_name(name) ||
            !(hex_id(identity,64) || same(identity,"-")) || !disk_identity(name,(unsigned long long)sequence))
            continue;
        bool seen=false;
        for (size_t i=0;i<disks_count;i++)
            if (disks[i].seq==(unsigned long long)sequence)
                seen=true;
        if (!seen) {
            struct disk retained={.seq=(unsigned long long)sequence,.at=-1,.temp=-1,.count=-1,.hot=hot,
                .threshold=(int)json_integer_value(json_object_get(record,"threshold")),
                .bay=(int)json_integer_value(json_object_get(record,"bay"))};
            strcpy(retained.name,name);
            strcpy(retained.identity,identity);
            snprintf(retained.fw,sizeof(retained.fw),"%.15s",fw ? fw : "unknown");
            snprintf(retained.health,sizeof(retained.health),"%.15s",health ? health : "unknown");
            disks[disks_count++]=retained;
        }
    }
}

static bool json_publish(const char *path,json_t *object,mode_t mode)
{
    char *text=json_dumps(object,JSON_COMPACT|JSON_ENSURE_ASCII);
    if (!text)
        return false;
    bool okay=publish(path,text,mode);
    free(text);
    return okay;
}

#include "generation.h"

static void notify(const char *level,const char *code,const char *message)
{
    if (*fixture)
        return;
    pid_t pid=fork();
    if (pid==0) {
        const char *const command[]={"/usr/libexec/revival/storage-event",level,code,message,NULL};
        execv(command[0],(char *const *)command);
        _exit(127);
    }
}

/* Keep per-array transitions independent of the highest priority alert.
 * Never announce clearance across device generations or on a missed scan. */
static const char *bbl_alert(const struct array *a)
{
    switch (a->bbl.status) {
    case BBL_CLEAR: return "raid-bbl-cleared";
    case BBL_RISK: return "raid-bbl";
    case BBL_OVERLAP: return "raid-bbl-overlap";
    default: return "raid-bbl-unknown";
    }
}

static void bbl_transition(const struct array *a,json_t *previous)
{
    json_t *old=json_object_get(json_object_get(previous,"mirrors"),a->name);
    const char *before=json_string_value(json_object_get(old,"code"));
    const char *code=bbl_alert(a);
    if (!before || json_integer_value(json_object_get(old,"sequence"))!=a->sequence) {
        if (a->bbl.status==BBL_CLEAR)
            return;
    } else if (same(code,before))
        return;
    char line[129];
    const char *message=a->bbl.status==BBL_OVERLAP ? "Settori difettosi su entrambe le copie, possibile perdita di dati" :
        a->bbl.status==BBL_RISK ? "Verificare i dischi, ridondanza potenzialmente incompleta" :
        a->bbl.status==BBL_CLEAR ? "Nessuna anomalia MD residua visibile, integrita dei dati da verificare" :
        "Verifica degli intervalli difettosi incompleta";
    snprintf(line,sizeof(line),"%s: %s",a->name,message);
    notify(a->bbl.status==BBL_CLEAR ? "info" : a->bbl.status==BBL_UNKNOWN ? "warning" : "error",code,line);
}

static bool publish_alert(const struct alert *alert,json_t *history,json_t *previous)
{
    if (!alert->code) {
        return remove_runtime(ALERT);
    }
    char key[192];
    if (alert->volume)
        snprintf(key,sizeof(key),"%s:%s:%.79s:%u:%lld",alert->code,severity(alert->priority),alert->volume->mount,
            alert->volume->mount_id,alert->volume->sequence);
    else
        snprintf(key,sizeof(key),"%s:%s:%d:%.42s",alert->code,severity(alert->priority),alert->bay,alert->subject);
    const char *previous_key=json_string_value(json_object_get(previous,"alert"));
    const char *previous_id=json_string_value(json_object_get(previous,"alert_id"));
    char id[33];
    bool reuse=previous_key && same(previous_key,key) && previous_id && hex_id(previous_id,32);
    if (reuse) {
        strcpy(id,previous_id);
    } else {
        unsigned char bytes[16];
        if (getrandom(bytes,sizeof(bytes),GRND_NONBLOCK)!=(ssize_t)sizeof(bytes))
            return false;
        for (size_t i=0;i<sizeof(bytes);i++)
            snprintf(id+i*2,3,"%02x",(unsigned)bytes[i]);
    }
    json_object_set_new(history,"alert",json_string(key));
    json_object_set_new(history,"alert_id",json_string(id));
    char location[8]="-", line[128];
    if (alert->bay)
        snprintf(location,sizeof(location),"%d",alert->bay);
    snprintf(line,sizeof(line),"v2 %lld %s %s %s %s\n",now,severity(alert->priority),alert->code,location,id);
    return publish(ALERT,line,0644);
}

/* Keep both attributes bound to the same mounted ext4 instance. */
#define EXT4_ABSENT (-2)
static long long ext4_number(int dir,const char *name)
{
    char line[12], extra;
    int fd=openat(dir,name,O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK);
    if (fd<0)
        return errno==ENOENT ? EXT4_ABSENT : -1;
    struct stat st;
    ssize_t len=fstat(fd,&st)==0 && S_ISREG(st.st_mode) ? read(fd,line,sizeof(line)) : -1;
    bool ok=len>=2 && (size_t)len<sizeof(line) && line[len-1]=='\n' &&
        !memchr(line,0,len) && (len==2 || line[0]!='0') && read(fd,&extra,1)==0;
    if (close(fd) || !ok)
        return -1;
    line[len-1]=0;
    long long value=numeric(line);
    return value>4294967295LL ? -1 : value;
}

/* An old kernel has a readable errors_count and no forced_shutdown.
 * A historical count alone must not be interpreted as a shutdown. */
static bool ext4_operational(const char *device,long long *errors)
{
    char path[PATH_MAX], relative[128];
    struct stat start,end;
    *errors=-1;
    int n=snprintf(relative,sizeof(relative),"/sys/fs/ext4/%s",device);
    if (!*device || n<0 || (size_t)n>=sizeof(relative) || !located(path,sizeof(path),relative))
        return false;
    int dir=open(path,O_RDONLY|O_DIRECTORY|O_CLOEXEC|O_NOFOLLOW);
    if (dir<0)
        return false;
    long long forced=ext4_number(dir,"forced_shutdown");
    *errors=ext4_number(dir,"errors_count");
    bool valid=fstat(dir,&start)==0 && lstat(path,&end)==0 &&
        start.st_dev==end.st_dev && start.st_ino==end.st_ino && S_ISDIR(end.st_mode);
    if (close(dir) || !valid)
        return false;
    return forced==0 || (forced==EXT4_ABSENT && *errors>=0);
}

static int capacity(struct volume *volume)
{
    if (!same(volume->mount,PRIMARY) || same(volume->availability,"unmounted"))
        return -1;
    char line[96], generation[24], extra, path[128];
    long long stamp;
    int used;
    if (!*volume->device || !value("/run/revival-storage-events/protection-capacity",line,sizeof(line)) ||
        sscanf(line,"%23s %lld %d %c",generation,&stamp,&used,&extra)!=3 ||
        stamp<0 || stamp>now || now-stamp>3600 || used<0 || used>100)
        return -1;
    snprintf(path,sizeof(path),"/sys/class/block/%s/diskseq",volume->device);
    long long current=read_number(path);
    if (current<=0 || current!=numeric(generation))
        return -1;
    volume->sequence=current;
    volume->space=used>=CAPACITY_CRITICAL ? SPACE_CRITICAL : SPACE_NORMAL;
    char prior_generation[24], state[8];
    if (volume->space==SPACE_NORMAL && value("/run/revival-storage-events/space",line,sizeof(line)) &&
        sscanf(line,"%23s %7s %c",prior_generation,state,&extra)==2 &&
        same(generation,prior_generation) && same(state,"warning"))
        volume->space=SPACE_LOW;
    return used;
}

static enum space_level additional_level(int used,enum space_level prior)
{
    if (used>=CAPACITY_CRITICAL)
        return SPACE_CRITICAL;
    if (capacity_warning && (used>=capacity_warning ||
        (used>capacity_warning-2 && prior>=SPACE_LOW)))
        return SPACE_LOW;
    return SPACE_NORMAL;
}

static void capacity_transition(const struct volume *v,enum space_level prior,int used)
{
    if (v->space==prior || (v->space==SPACE_NORMAL && prior<SPACE_LOW))
        return;
    char message[128];
    const char *code=v->space==SPACE_CRITICAL ? "volume-space-critical" :
        v->space==SPACE_LOW ? "volume-space-low" : "volume-space-recovered";
    const char *title=v->space==SPACE_CRITICAL ? "Spazio critico" :
        v->space==SPACE_LOW ? "Spazio in esaurimento" : "Spazio ristabilito";
    snprintf(message,sizeof(message),"%s: %.79s (%d%%)",title,v->mount,used);
    notify(v->space==SPACE_CRITICAL ? "error" : v->space==SPACE_LOW ? "warning" : "info",code,message);
}

static int additional_capacity(struct volume *v,json_t *previous,json_t *history)
{
    if (same(v->availability,"unmounted"))
        return -1;
    struct array *array=find_array(v->dev);
    if (!array)
        return -1;
    char path[128];
    snprintf(path,sizeof(path),"/sys/class/block/%.31s/diskseq",array->name);
    v->sequence=read_number(path);
    if (v->sequence<=0 || !v->mount_id)
        return -1;
    json_t *saved=json_object_get(previous,v->mount);
    enum space_level prior=SPACE_UNKNOWN;
    long long sampled=-1;
    int used=-1;
    if (json_integer_value(json_object_get(saved,"sequence"))==v->sequence &&
        json_integer_value(json_object_get(saved,"mount_id"))==v->mount_id) {
        json_t *stamp=json_object_get(saved,"sampled"), *usage=json_object_get(saved,"used");
        long long old=json_integer_value(usage), level=json_integer_value(json_object_get(saved,"space"));
        if (json_is_integer(stamp) && json_is_integer(usage) && old>=0 && old<=100) {
            sampled=json_integer_value(stamp);
            used=(int)old;
            if (level>=SPACE_NORMAL && level<=SPACE_CRITICAL)
                prior=(enum space_level)level;
        }
    }
    if (capacity_interval && !*fixture && (sampled<0 || now-sampled>=capacity_interval)) {
        bool spinning=false;
        for (size_t i=0;i<disks_count;i++) {
            if ((array->disk_mask & (1U<<i)) && disks[i].fresh && now-disks[i].at<=90)
                spinning=true;
        }
        unsigned int major_no, minor_no;
        struct stat st;
        struct statvfs stats;
        if (spinning && sscanf(array->dev,"%u:%u",&major_no,&minor_no)==2) {
            int fd=open(v->mount,O_PATH|O_CLOEXEC|O_NOFOLLOW|O_DIRECTORY);
            if (fd>=0) {
                if (fstat(fd,&st)==0 && st.st_dev==makedev(major_no,minor_no) &&
                    fstatvfs(fd,&stats)==0 && stats.f_blocks>0 && stats.f_bfree<=stats.f_blocks) {
                    unsigned long long allocated=stats.f_blocks-stats.f_bfree;
                    double usable=(double)allocated+stats.f_bavail;
                    if (usable>0) {
                        double percent=100.0*(double)allocated/usable;
                        used=(int)percent+((int)percent<percent);
                        sampled=now;
                    }
                }
                close(fd);
            }
        }
    }
    if (used<0 || used>100 || sampled<0 || sampled>now)
        return -1;
    bool fresh=now-sampled<=3600;
    if (fresh) {
        v->space=additional_level(used,prior);
        v->previous_space=prior;
    }
    json_object_set_new(history,v->mount,json_pack("{s:I,s:I,s:I,s:i,s:i}",
        "sequence",(json_int_t)v->sequence,"mount_id",(json_int_t)v->mount_id,
        "sampled",(json_int_t)sampled,"used",used,"space",fresh ? v->space : prior));
    return fresh ? used : -1;
}

static json_t *volume_status(const struct volume *volume,const char *media_root)
{
    json_t *services=json_array();
    if (same(volume->mount,PRIMARY)) {
        static const char *const dependencies[]={"smb","nfs","rtorrent","amule"};
        for (size_t i=0;i<sizeof(dependencies)/sizeof(dependencies[0]);i++)
            json_array_append_new(services,json_string(dependencies[i]));
    }
    if (same(volume->mount,media_root))
        json_array_append_new(services,json_string("media"));
    const char *space=volume->space==SPACE_CRITICAL ? "critical" :
        volume->space==SPACE_LOW ? "warning" : volume->space==SPACE_NORMAL ? "normal" : NULL;
    return json_pack("{s:s,s:s,s:s,s:o,s:o,s:o}","mountpoint",volume->mount,"device",volume->device,
        "availability",volume->availability,"used_percent",volume->use>=0 ? json_integer(volume->use) : json_null(),
        "space",space ? json_string(space) : json_null(),"services",services);
}

static bool partition_of(const char *device,const char *disk)
{
    size_t length=strlen(disk);
    return !strncmp(device,disk,length) && (!device[length] ||
        (isdigit((unsigned char)device[length]) &&
         strspn(device+length,"0123456789")==strlen(device+length)));
}

static long long uptime_seconds(void)
{
    char uptime[64];
    if (!value("/proc/uptime",uptime,sizeof(uptime)))
        return -1;
    uptime[strcspn(uptime,".")]='\0';
    return numeric(uptime);
}

static bool power_allowed(void)
{
    return !exists(STATE "/storage-layout-hold") &&
        !exists(STATE "/storage-layout-integrity-pending") &&
        !exists("/run/revival-supervision/maintenance") &&
        !exists("/run/revival-supervision/shutdown");
}

/* Check the exact reservation again at the boundary of orderly shutdown.
 * The caller still checks its normal gate, ownership and transition locks. */
static int authorize(const char *token)
{
    char marker[32], key[384];
    int fd=open_lock(RUN "/handoff.lock");
    if (fd<0)
        return 1;
    int rc=try_lock(fd);
    if (rc)
        return rc;
    if (numeric(token)<=0 || exists(PENDING) || exists(OVERFLOW) || !power_allowed() ||
        !value(RUN "/shutdown-episode",marker,sizeof(marker)) || !same(marker,token) ||
        !value(RUN "/power-reservation",marker,sizeof(marker)) || !same(marker,token))
        return 1;
    if (exists(RUN "/power-attempt") &&
        (!value(RUN "/power-attempt",marker,sizeof(marker)) || numeric(marker)<=0 ||
         numeric(marker)==numeric(token)))
        return 1;
    int raid=open_lock("/run/revival-raid-startup.lock");
    if (raid<0)
        return 1;
    if (flock(raid,LOCK_SH|LOCK_NB))
        return errno==EWOULDBLOCK ? BUSY : 1;
    json_auto_t *history=record_read(RUN "/history",32768,false);
    const char *policy=json_string_value(json_object_get(history,"confirmed_policy"));
    const char *device=json_string_value(json_object_get(history,"confirmed_device"));
    long long seq=json_integer_value(json_object_get(history,"confirmed_sequence"));
    long long at=json_integer_value(json_object_get(history,"confirmed_at"));
    long long since=json_integer_value(json_object_get(history,"confirmed_since"));
    long long clock=uptime_seconds();
    struct settings live=read_policy();
    policy_key(&live,key);
    bool valid=live.shutdown && policy && same(policy,key) && device && disk_name(device) &&
        seq>0 && disk_identity(device,seq) &&
        json_integer_value(json_object_get(history,"shutdown_episode"))==numeric(token) &&
        clock>=since && clock-since<=30 && clock>=at && clock-at<=90;
    /* No destructive step has begun. Refusal leaves the reservation
     * retryable. Once claimed, never dispatch this episode a second time. */
    char from[PATH_MAX], to[PATH_MAX];
    if (!valid || !located(from,sizeof(from),RUN "/power-reservation") ||
        !located(to,sizeof(to),RUN "/power-attempt"))
        return 1;
    return rename(from,to)==0 ? 0 : 1;
}

/* A transaction lives on the same trusted /run tmpfs as the queue. The
 * queue head remains the veto through the proof rename. Staging
 * the actual gate inode distinguishes two byte-identical publications.
 * Neither a probability of inode reuse nor a wall clock is a commit token:
 * here the new inode coexists with the old one until the atomic rename. */
#define PREPARED RUN "/history.prepared"
#define NEXT_GATE RUN "/gate.next"
#define HISTORY RUN "/history"
#define GATE RUN "/gate"

#ifdef SYS01_TEST
static void transaction_cut(const char *point)
{
    const char *cut=getenv("SYS01_CRASH");
    if (*fixture && cut && same(point,cut))
        _exit(86);
}
#else
#define transaction_cut(point) ((void)0)
#endif

static bool move_runtime(const char *source,const char *target)
{
    char from[PATH_MAX], to[PATH_MAX];
    return located(from,sizeof(from),source) && located(to,sizeof(to),target) &&
        rename(from,to)==0;
}

/* Return 1 for an admissible regular file, 0 for absence, -1 for any error. */
static int staged_file(const char *name,mode_t mode,struct stat *st)
{
    char path[PATH_MAX];
    if (!located(path,sizeof(path),name))
        return -1;
    if (lstat(path,st)<0)
        return errno==ENOENT ? 0 : -1;
    return S_ISREG(st->st_mode) && (st->st_mode&07777)==mode &&
        st->st_uid==geteuid() && st->st_nlink==1 && st->st_size>0 ? 1 : -1;
}

static bool save_history(const char *target,json_t *history)
{
    /* Never install a history which the normal reader cannot reopen. */
    char *text=json_dumps(history,JSON_COMPACT|JSON_ENSURE_ASCII);
    bool ok=text && strlen(text)<=32768 && publish(target,text,0600);
    free(text);
    return ok;
}

static json_t *last_receipt(json_t *history)
{
    json_t *list=json_object_get(history,"receipts");
    size_t n=json_array_size(list);
    return n && n<=LIMIT ? json_array_get(list,n-1) : NULL;
}

static bool commit_history(void)
{
    if (!move_runtime(PREPARED,HISTORY))
        return false;
    transaction_cut("history");
    return true;
}

/* One observation spans at most this boot and this writer version. The
 * watermark in history survives receipt eviction. Neither a superseded
 * input nor an abandoned proposal constitutes a publication. */
#define PROOF RUN "/gate-proof"
#define PROOF_SIZE 192
#define CLASSES 5

/* Strict decimal fields with exactly one separator. */
static bool decimal_fields(const char *line,long long *numbers,size_t count)
{
    if (!line || strncmp(line,"v1 ",3))
        return false;
    line+=3;
    for (size_t i=0;i<count;i++) {
        char *end;
        if (*line<'0' || *line>'9')
            return false;
        errno=0;
        numbers[i]=strtoll(line,&end,10);
        if (errno || (line[0]=='0' && end!=line+1) ||
            *end!=(i+1==count ? '\n' : ' '))
            return false;
        line=end+1;
    }
    return !*line;
}

static bool proof_read(char data[PROOF_SIZE])
{
    int fd;
    struct stat st;
    char path[PATH_MAX];
    if (!located(path,sizeof(path),PROOF))
        return false;
    data[0]='\0';
    fd=open(path,O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK);
    if (fd<0)
        return errno==ENOENT;
    bool ok=fstat(fd,&st)==0 && S_ISREG(st.st_mode) && (st.st_mode&07777)==0644 &&
        st.st_uid==geteuid() && st.st_gid==getegid() && st.st_nlink==1 && st.st_size>0 && st.st_size<PROOF_SIZE &&
        read(fd,data,PROOF_SIZE)==st.st_size && !memchr(data,0,st.st_size);
    if (ok)
        data[st.st_size]='\0';
    return close(fd)==0 && ok;
}

/* Gate and proof inherit the same trusted /run mount. First three numbers
 * are published generation, gate inode, gate uptime. Then five gate bits
 * and the most recent published set generation for each bit in v1 order. */
static bool proof_make(json_t *history,const char *base,char out[PROOF_SIZE])
{
    long long gate[1+CLASSES], old[3+2*CLASSES]={0};
    long long id=json_integer_value(json_object_get(history,"evaluated_id"));
    long long ino=json_integer_value(json_object_get(history,"gate_inode"));
    long long ack=json_integer_value(json_object_get(history,"previous_id"));
    json_t *record=json_object_get(history,"gate");
    const char *line=json_string_value(record);
    if (!line || strlen(line)!=json_string_length(record) || !decimal_fields(line,gate,1+CLASSES) ||
        ino<=0 || id<=ack || ack<0 || (*base &&
        (!decimal_fields(base,old,3+2*CLASSES) || !old[0] || old[0]>ack || !old[1])))
        return false;
    long long last[CLASSES];
    for (size_t i=0;i<CLASSES;i++) {
        last[i]=old[3+CLASSES+i];
        if (gate[1+i]>1 || old[3+i]>1 || last[i]>old[0] ||
            (*base && (last[i]==old[0])!=(old[3+i]==1)))
            return false;
        if (gate[1+i])
            last[i]=id;
    }
    int length=snprintf(out,PROOF_SIZE,
        "v1 %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld\n",
        id,ino,gate[0],gate[1],gate[2],gate[3],gate[4],gate[5],
        last[0],last[1],last[2],last[3],last[4]);
    return length>0 && length<PROOF_SIZE;
}

static const char *proof_value(json_t *value)
{
    const char *s=json_string_value(value);
    return s && strlen(s)==json_string_length(value) ? s : NULL;
}

static bool proof_parent(json_t *previous,const char *base)
{
    json_t *record=json_object_get(previous,"gate_proof");
    if (!record)
        return true; /* First publication or a legacy history. */
    const char *prior=proof_value(record);
    return prior && *prior && same(base,prior);
}

static bool proof_stage(json_t *history,json_t *previous)
{
    char base[PROOF_SIZE], next[PROOF_SIZE];
    if (!proof_read(base) || !proof_parent(previous,base) || !proof_make(history,base,next))
        return false;
    return !json_object_set_new(history,"proof_base",json_string(base)) &&
        !json_object_set_new(history,"gate_proof",json_string(next));
}

static bool proof_publish(const char *next)
{
    if (!next || !publish(PROOF,next,0644))
        return false;
    transaction_cut("proof");
    return true;
}

/* Replay only the missing renames, with pending still visible. A torn or
 * unrelated predecessor is not a license to forget an intervening veto. */
static bool recover_proof(json_t *history,json_t *previous,bool staged)
{
    char live[PROOF_SIZE], next[PROOF_SIZE];
    const char *base=proof_value(json_object_get(history,"proof_base"));
    const char *expected=proof_value(json_object_get(history,"gate_proof"));
    if (!base || !expected || !proof_make(history,base,next) || !same(next,expected) ||
        (staged && !proof_parent(previous,base)) || !proof_read(live))
        return false;
    if (!staged && same(live,next))
        return true;
    return same(live,base) && (!staged || commit_history()) && proof_publish(next);
}

static bool commit_gate(json_t *history,json_t *previous,json_t *row,const char *gate)
{
    struct stat st;
    json_t *last=last_receipt(history);
    long long ack=json_integer_value(json_object_get(previous,"evaluated_id"));
    if (!last || !publish(NEXT_GATE,gate,0644))
        return false;
    transaction_cut("staging");
    if (staged_file(NEXT_GATE,0644,&st)!=1 ||
        (json_int_t)st.st_ino<=0 ||
        json_object_set_new(history,"gate_inode",json_integer((json_int_t)st.st_ino)) ||
        json_object_set_new(history,"previous_id",json_integer(ack)) ||
        json_object_set(history,"request",row) ||
        json_object_set_new(history,"gate",json_string(gate)) ||
        json_object_set(last,"gate",json_object_get(history,"gate")) ||
        json_object_set_new(last,"gate_published",json_true()) ||
        !proof_stage(history,previous) ||
        !save_history(PREPARED,history))
        return false;
    transaction_cut("prepared");
    if (!move_runtime(NEXT_GATE,GATE))
        return false;
    transaction_cut("gate");
    return commit_history() && proof_publish(proof_value(json_object_get(history,"gate_proof")));
}

static bool gate_matches(const char *name,json_t *history)
{
    struct stat st;
    char data[160];
    json_t *gate=json_object_get(history,"gate");
    json_int_t inode=json_integer_value(json_object_get(history,"gate_inode"));
    size_t n=json_string_length(gate);
    if (!n || n>=sizeof(data) || inode<=0 ||
        staged_file(name,0644,&st)!=1 || (json_int_t)st.st_ino!=inode ||
        st.st_size!=(off_t)n)
        return false;
    FILE *f=open_input(name);
    if (!f)
        return false;
    bool ok=fread(data,1,n,f)==n && !memcmp(data,json_string_value(gate),n);
    return fclose(f)==0 && ok;
}

/* Only the owner, under handoff.lock, may finish a staged head. Never
 * recalculate a published decision, refresh its time or emit a second gate.
 * Before the gate rename the world may have changed: keep the evidence and
 * hysteresis, but require a new admitted sample before allowing service. */
static bool recover_gate(json_t *rows,json_t *previous,long long ack)
{
    struct stat st;
    int staged=staged_file(PREPARED,0600,&st);
    if (staged<0 || (staged && st.st_size>32768))
        return false;
    json_t *row=json_array_get(rows,0);
    long long id=request_id(row);
    json_auto_t *history=staged ? record_read(PREPARED,32768,false) : json_incref(previous);
    json_t *last=last_receipt(history);
    json_t *published=json_object_get(last,"gate_published");
    if (!staged && !published)
        return !json_object_get(history,"gate_inode") &&
            staged_file(NEXT_GATE,0644,&st)==0; /* Superseded or legacy. */
    if (!last || id!=json_integer_value(json_object_get(history,"evaluated_id")) ||
        id!=request_id(last) || !json_equal(row,json_object_get(history,"request")) ||
        !json_is_boolean(published) || !json_equal(published,json_object_get(last,"current")) ||
        !json_equal(json_object_get(history,"gate"),json_object_get(last,"gate")) ||
        !json_is_boolean(json_object_get(history,"p2p_paused")) ||
        !json_is_integer(json_object_get(history,"p2p_clear_since")) ||
        !json_is_string(json_object_get(history,"policy")))
        return false;
    json_auto_t *status=record_read(RUN "/status.json",32768,false);
    if (json_integer_value(json_object_get(status,"evaluated_generation"))!=id ||
        !json_is_integer(json_object_get(last,"evaluated")) ||
        !json_equal(json_object_get(status,"sample_uptime"),json_object_get(last,"evaluated")) ||
        !json_is_string(json_object_get(last,"mode")) ||
        !json_equal(json_object_get(status,"mode"),json_object_get(last,"mode")))
        return false;
    if (staged) {
        json_t *prior=json_object_get(previous,"receipts");
        json_t *next=json_object_get(history,"receipts");
        size_t n=json_array_size(prior);
        if (id<=ack || !json_is_integer(json_object_get(history,"previous_id")) ||
            json_integer_value(json_object_get(history,"previous_id"))!=ack ||
            n>LIMIT || json_array_size(next)!=(n==LIMIT ? LIMIT : n+1))
            return false;
        size_t first=n==LIMIT ? 1 : 0;
        for (size_t i=first;i<n;i++)
            if (!json_equal(json_array_get(prior,i),json_array_get(next,i-first)))
                return false;
    }
    int waiting=staged_file(NEXT_GATE,0644,&st);
    if (waiting<0)
        return false;
    if (!waiting) {
        if (!json_is_true(published))
            return !staged;
        return gate_matches(GATE,history) && recover_proof(history,previous,staged!=0);
    }
    if (!gate_matches(NEXT_GATE,history))
        return false;
    if (staged) {
        bool resync=false;
        for (size_t i=1;i<json_array_size(rows);i++)
            if (json_is_true(json_object_get(json_array_get(rows,i),"submit")))
                resync=true;
        /* Never clear a real overflow. Only the normal submit path can. */
        if (!resync && !publish(OVERFLOW,"sample-required\n",0600))
            return false;
        const char *keys[]={"last_confirmed","last_critical"};
        if (json_object_set_new(last,"current",json_false()) ||
            json_object_set_new(last,"gate_published",json_false()))
            return false;
        for (size_t i=0;i<sizeof(keys)/sizeof(*keys);i++)
            if (request_id(json_object_get(history,keys[i]))==id &&
                json_object_set(history,keys[i],last))
                return false;
        json_t *prior=json_object_get(previous,"gate_proof");
        json_object_del(history,"proof_base");
        json_object_del(history,"gate_proof");
        if ((prior && json_object_set(history,"gate_proof",prior)) ||
            !save_history(PREPARED,history) || !commit_history())
            return false;
    } else if (json_is_true(published))
        return false;
    return remove_runtime(NEXT_GATE);
}

/* Called with evaluate.lock held, without any sampler or handoff lock. */
static bool evaluate(int handoff, json_t *previous, json_t *request, bool latest, int *result)
{
    const long long id=request_id(request);
    json_auto_t *history=json_object();
    if (!history)
        return false;
    disks_count=arrays_count=volumes_count=0;
    memset(disks,0,sizeof(disks));
    memset(arrays,0,sizeof(arrays));
    memset(volumes,0,sizeof(volumes));
    input_stamp=-1;
    input_expired=false;
    long long previous_warning=json_integer_value(json_object_get(previous,"capacity_warning"));
    if (!capacity_warning && previous_warning>=50 && previous_warning<=CAPACITY_CRITICAL)
        capacity_warning=(int)previous_warning;
    if (capacity_warning)
        json_object_set_new(history,"capacity_warning",json_integer(capacity_warning));
    json_auto_t *array_info=json_array(),*volume_info=json_array();
    const struct settings settings=read_policy();
    char key[384];
    policy_key(&settings,key);
    bool policy_match=same(key,json_string_value(json_object_get(request,"policy")));
    const char *old_policy=json_string_value(json_object_get(previous,"policy"));
    bool changed=old_policy && !same(old_policy,key);
    if (json_object_set_new(history,"policy",json_string(key)))
        return false;
    long long confirmed_at=-1;
    const struct disk *confirmed=NULL;
    struct alert alert={0};
    bool cooling=false, thermal_pause=false, hottest_confirmed=false;
    bool primary_stop=false, full=false, indexing_hold=false;
    bool manual_hold=exists(STATE "/storage-layout-hold") ||
        exists(STATE "/storage-layout-integrity-pending");
    disk_observations(&settings);
    retain_disk_warnings(previous);
    /* Only the optional live filesystem measurement needs the RAID
     * transition lock. Never block a transition or repeat a historical probe. */
    int raid=-1, capacity_rc=0;
    if (capacity_interval) {
        if (!latest || input_expired)
            capacity_rc=76;
        else {
            raid=open_lock("/run/revival-raid-startup.lock");
            if (raid<0)
                capacity_rc=1;
            else if (flock(raid,LOCK_SH|LOCK_NB))
                capacity_rc=errno==EWOULDBLOCK ? BUSY : 1;
        }
        if (capacity_rc) {
            capacity_interval=0;
            if (capacity_rc==1 || !*result)
                *result=capacity_rc;
        }
    }
    array_observations();
    volume_observations();
    char media_root[80]="";
    value("/run/revival-media/published-mountpoint",media_root,sizeof(media_root));

    for (size_t i=0;i<arrays_count;i++) {
        struct array *a=&arrays[i];
        for (size_t j=0;j<disks_count;j++) {
            const struct disk *disk=&disks[j];
            if (member_of(disk,a)) {
                a->disk_mask|=1U<<j;
                if (same(disk->fw,"failed"))
                    a->failed_disks++;
            }
        }
        if (a->missing>0)
            selected_alert(&alert,a->remaining==0 ? 62 : 45,"raid-degraded",0,a->name);
        else if (same(a->action,"recover") || same(a->action,"resync") || same(a->action,"reshape"))
            selected_alert(&alert,10,"raid-rebuild",0,a->name);
        json_auto_t *row=json_pack("{s:s,s:s,s:s,s:s,s:o,s:o,s:s,s:i}",
            "name",a->name,"level",a->level,"state",a->state,"sync_action",a->action,
            "missing",a->missing>=0 ? json_integer(a->missing) : json_null(),
            "tolerance_remaining",a->remaining>=0 ? json_integer(a->remaining) : json_null(),
            "availability",a->availability,"smart_failed_members",a->failed_disks);
        if (!row || json_array_append(array_info,row))
            return false;
        if (a->mirror) {
            char buf[BBL_JSON_SIZE];
            if (!bbl_json(&a->bbl,buf,sizeof(buf)) ||
                json_object_set_new(row,"bbl",json_loads(buf,0,NULL)))
                return false;
            if (a->bbl.status!=BBL_CLEAR)
                selected_alert(&alert,a->bbl.status==BBL_OVERLAP ? 76 :
                    a->bbl.status==BBL_RISK ? 63 : 46,bbl_alert(a),0,a->name);
        }
    }
    for (size_t i=0;i<volumes_count;i++) {
        struct volume *v=&volumes[i];
        bool primary=same(v->mount,PRIMARY);
        v->use=primary ? capacity(v) : additional_capacity(v,previous,history);
        bool media=same(v->mount,media_root);
        if (!same(v->availability,"unmounted")) {
            long long errors;
            bool available=ext4_operational(v->device,&errors);
            if (errors>0)
                selected_alert(&alert,65,"ext4-errors",0,v->mount);
            if ((primary || media) && !available) {
                selected_alert(&alert,72,"filesystem-unavailable",0,v->mount);
                if (primary)
                    primary_stop=true;
                if (media)
                    indexing_hold=true;
            }
        }
        if (same(v->availability,"read-only") ||
             (primary && !manual_hold && same(v->availability,"unmounted") &&
                exists("/run/revival-supervision/snapshot"))) {
            selected_alert(&alert,72,"filesystem-unavailable",0,v->mount);
            if (primary && !manual_hold)
                primary_stop=true;
            if (same(v->mount,media_root))
                indexing_hold=true;
        }
        if (v->space==SPACE_CRITICAL) {
            if (selected_alert(&alert,64,"volume-full",0,v->mount)) alert.volume=v;
            if (primary) full=true;
            if (same(v->mount,media_root)) indexing_hold=true;
        } else if (v->space==SPACE_LOW) {
            if (selected_alert(&alert,42,"space-low",0,v->mount)) alert.volume=v;
        }
        json_array_append_new(volume_info,volume_status(v,media_root));
    }

    if (raid>=0)
        close(raid);
    for (size_t i=0;i<disks_count;i++) {
        struct disk *disk=&disks[i];
        char key[24];
        snprintf(key,sizeof(key),"%llu",disk->seq);
        disk_history(disk,json_object_get(previous,key));
        if (!policy_match || changed)
            disk->hits=0;
        if (observe_heat(disk) && policy_match) {
            hottest_confirmed=true;
            if (disk->at>confirmed_at) {
                confirmed_at=disk->at;
                confirmed=disk;
            }
        }
        if (!policy_match)
            disk->hits=0;
        if (disk->hot) {
            cooling=true;
            thermal_pause=true;
            selected_alert(&alert,80,"heat",disk->bay,disk->name);
        } else if (disk->fresh && disk->temp>=disk->threshold-10) {
            cooling=true;
            selected_alert(&alert,53,"heat",disk->bay,disk->name);
        }
        bool redundant=true, primary=false, on_array=false;
        bool primary_on_disk=false;
        for (size_t v=0;v<volumes_count;v++)
            if (same(volumes[v].mount,PRIMARY) && partition_of(volumes[v].device,disk->name))
                primary_on_disk=true;
        for (size_t j=0;j<arrays_count;j++) {
            const struct array *array=&arrays[j];
            if (!(array->disk_mask & (1U<<i))) continue;
            on_array=true;
            if (array->remaining<=0 || array->remaining<array->failed_disks ||
                (array->missing>0 && array->remaining==array->failed_disks))
                redundant=false;
            for (size_t v=0;v<volumes_count;v++)
                if (same(volumes[v].mount,PRIMARY) && same(volumes[v].device,array->name))
                    primary=true;
        }
        redundant=redundant && on_array && !primary_on_disk;
        if (same(disk->fw,"failed")) {
            selected_alert(&alert,redundant ? 58 : 78,"smart-failure",disk->bay,disk->name);
            if ((primary || primary_on_disk) && !redundant)
                primary_stop=true;
        } else if (same(disk->health,"degrading") || same(disk->health,"critical")) {
            selected_alert(&alert,on_array && !redundant ? 62 : 54,"disk-degrading",disk->bay,disk->name);
        } else if (same(disk->health,"attention")) {
            selected_alert(&alert,31,"smart-warning",disk->bay,disk->name);
        }
        if (disk->timeout_increased)
            selected_alert(&alert,on_array && !redundant ? 47 : 38,"scsi-timeouts",disk->bay,disk->name);
        remember_disk(history,disk,key);
    }
    bool fan_fault=json_is_true(json_object_get(previous,"fan_fault"));
    char pic[200], *stamp;
    if (value("/run/revival-thermal/chassis",pic,sizeof(pic)) &&
        (stamp=strstr(pic," uptime_s=")) && strstr(pic,"read=sampled") &&
        numeric(stamp+10)>=0 && numeric(stamp+10)<=now && now-numeric(stamp+10)<=15) {
        if (strstr(pic," fan_last=fault "))
            fan_fault=true;
        else if (strstr(pic," fan_last=normal "))
            fan_fault=false;
    }
    if (fan_fault) {
        cooling=true;
        thermal_pause=true;
        selected_alert(&alert,85,"fan-fault",0,"PIC");
    }
    json_object_set_new(history,"fan_fault",json_boolean(fan_fault));

    bool pause=thermal_pause || primary_stop;
    long long clear_since=-1;
    if (!pause && json_is_true(json_object_get(previous,"p2p_paused"))) {
        bool primary_writable=false;
        for (size_t i=0;i<volumes_count;i++) {
            if (same(volumes[i].mount,PRIMARY) && same(volumes[i].availability,"read-write"))
                primary_writable=true;
        }
        json_t *record=json_object_get(previous,"p2p_clear_since");
        long long old=json_is_integer(record) ? json_integer_value(record) : -1;
        if (primary_writable && !manual_hold)
            clear_since=(old<0 || old>now) ? now : old;
        pause=clear_since<0 || now-clear_since<30;
    }
    json_object_set_new(history,"p2p_paused",json_boolean(pause));
    json_object_set_new(history,"p2p_clear_since",json_integer(clear_since));

#ifdef SYS01_TEST
    if (*fixture && getenv("SYS01_PAUSE")) {
        unsetenv("SYS01_PAUSE");
        raise(SIGSTOP);
    }
#endif
    /* Revalidate at commit, including the time spent waiting for admission.
     * A stale calculation is retryable, never an authorization. */
    if (flock(handoff,LOCK_EX)<0)
        return false;
    struct settings live=read_policy();
    char live_key[384];
    policy_key(&live,live_key);
    if (!same(key,live_key))
        return false;
    json_auto_t *rows=queue_read();
    if (!json_equal(json_array_get(rows,0),request))
        return false;
    bool current=json_array_size(rows)==1 && !exists(OVERFLOW);
    long long clock=uptime_seconds();
    if (clock<now)
        return false;
    if (current) {
        if (input_stamp>=0 && !input_expired && clock-input_stamp>330)
            return false;
        for (size_t i=0;i<disks_count;i++)
            if (!disk_identity(disks[i].name,disks[i].seq) ||
                (disks[i].fresh && clock-disks[i].at>300))
                return false;
    }
    long long episode=json_integer_value(json_object_get(previous,"shutdown_episode"));
    long long since=now;
    bool shutdown=settings.shutdown && hottest_confirmed && !manual_hold && power_allowed() &&
        clock-confirmed_at<=90;
    if (shutdown && !episode)
        episode=id;
    if (episode && thermal_pause) {
        /* Holds, policy changes and transient loss of eligibility must
         * not create a second attempt for a still-hot episode. */
        long long old_at=json_integer_value(json_object_get(previous,"confirmed_at"));
        if (confirmed_at<=old_at) {
            since=json_integer_value(json_object_get(previous,"confirmed_since"));
            shutdown=shutdown && confirmed_at==old_at;
            confirmed_at=old_at;
        }
        if (json_object_set_new(history,"shutdown_episode",json_integer(episode)) ||
            json_object_set_new(history,"confirmed_at",json_integer(confirmed_at)) ||
            json_object_set_new(history,"confirmed_since",json_integer(since)))
            return false;
        shutdown=shutdown && since<=clock && clock-since<=30;
    }
    if (shutdown && (json_object_set_new(history,"confirmed_policy",json_string(key)) ||
                     json_object_set_new(history,"confirmed_device",json_string(confirmed->name)) ||
                     json_object_set_new(history,"confirmed_sequence",json_integer(confirmed->seq))))
        return false;
    if (shutdown)
        selected_alert(&alert,100,"protective-shutdown",0,"thermal");
    const char *mode=shutdown ? "shutdown" : pause ? "paused" :
        full ? "limited" : alert.priority>=25 ? "warning" : "normal";
    /* No sleeping SATA path or volume scan under the handoff lock. A new
     * request before this point makes this result historical only. */
    json_auto_t *status=json_pack("{s:i,s:I,s:s,s:o,s:o,s:b,s:O,s:O,s:I}",
        "schema",1,"sample_uptime",(json_int_t)now,"mode",mode,
        "reason",alert.code ? json_string(alert.code) : json_null(),
        "reason_volume",alert.volume ? json_string(alert.volume->mount) : json_null(),
        "shutdown_armed",settings.shutdown,"arrays",array_info,"volumes",volume_info,
        "evaluated_generation",(json_int_t)id);
    if (!status)
        return false;
    if (!receipt(history,previous,id,input_stamp,mode,&alert,current,capacity_rc,policy_match))
        return false;
    if (!current) {
        /* Do not clear the visible alert, renotify it, or rearm a past
         * shutdown. Carry forward only the last externally published ID. */
        const char *keys[]={"alert","alert_id","gate_proof","mirrors"};
        for (size_t i=0;i<sizeof(keys)/sizeof(*keys);i++) {
            json_t *val=json_object_get(previous,keys[i]);
            if (val && json_object_set(history,keys[i],val))
                return false;
        }
        /* A superseded measurement may refresh used/sampled, but cannot
         * consume the notification transition belonging to the next tail. */
        for (size_t i=0;i<volumes_count;i++) {
            struct volume *v=&volumes[i];
            json_t *saved=json_object_get(history,v->mount);
            if (saved && v->space!=SPACE_UNKNOWN &&
                json_object_set_new(saved,"space",json_integer(v->previous_space)))
                return false;
        }
        return save_history(HISTORY,history);
    }
    json_auto_t *mirrors=json_object();
    for (size_t i=0;i<arrays_count;i++) {
        const struct array *a=&arrays[i];
        if (a->mirror && json_object_set_new(mirrors,a->name,json_pack("{s:I,s:s}",
                "sequence",(json_int_t)a->sequence,"code",bbl_alert(a))))
            return false;
    }
    if (json_object_set(history,"mirrors",mirrors))
        return false;
    char gate[160];
    snprintf(gate,sizeof(gate),"v1 %lld %d %d %d %d %d\n",shutdown ? since : now,
        pause,thermal_pause || primary_stop || indexing_hold,
        thermal_pause || primary_stop,full,shutdown);


    /* Recovery expects an unmounted filesystem. Keep the preventive
     * maintenance gate intact and admit only observed disk generations
     * without a critical health report, under the same cooling policy. */
    char recovery[192];
    size_t used=(size_t)snprintf(recovery,sizeof(recovery),"v1 %lld %d",now,thermal_pause || shutdown);
    for (size_t i=0;i<disks_count;i++) {
        const struct disk *disk=&disks[i];
        if (!same(disk->fw,"failed") && !same(disk->health,"critical") && !disk->hot)
            used+=(size_t)snprintf(recovery+used,sizeof(recovery)-used," %llu",disk->seq);
    }
    snprintf(recovery+used,sizeof(recovery)-used,"\n");
    char token[32];
    snprintf(token,sizeof(token),"%lld\n",episode);
    if (!publish(RUN "/recovery-gate",recovery,0644) ||
        !(cooling ? publish(RUN "/cooling","full\n",0644) : remove_runtime(RUN "/cooling")) ||
        !publish_alert(&alert,history,previous) ||
        !json_publish(RUN "/status.json",status,0644) ||
        !(episode && thermal_pause ? publish(RUN "/shutdown-episode",token,0600) :
                     remove_runtime(RUN "/shutdown-episode")) ||
        !commit_gate(history,previous,request,gate))
        return false;
    /* Side effects are dispatched only after the history watermark, hence
     * never repeated on a stale queue tail. Delivery is not acknowledged. */
    const char *old=json_string_value(json_object_get(previous,"alert_id"));
    const char *fresh=json_string_value(json_object_get(history,"alert_id"));
    for (size_t i=0;i<arrays_count;i++)
        if (arrays[i].mirror)
            bbl_transition(&arrays[i],previous);
    if (fresh && !alert.volume && alert.code && strncmp(alert.code,"raid-bbl",8) && (!old || !same(old,fresh)))
        notify(severity(alert.priority),alert.code,"Condizione rilevata dalla protezione storage");
    for (size_t i=0;i<volumes_count;i++) {
        struct volume *v=&volumes[i];
        if (!same(v->mount,PRIMARY) && v->space!=SPACE_UNKNOWN)
            capacity_transition(v,v->previous_space,v->use);
    }
    return true;
}

/* The submitter of a new snapshot either owns the drain or leaves an
 * immutable request for its owner. On an error the next call resumes at
 * the first generation not committed in history. */
static int process_requests(bool submit, bool drain)
{
    struct settings settings=read_policy();
    char key[384];
    policy_key(&settings,key);
    int handoff=open_lock(RUN "/handoff.lock");
    int owner=open_lock(RUN "/evaluate.lock");
    if (handoff<0 || owner<0)
        return 1;
    if (drain) {
        int admission=try_lock(handoff);
        if (admission)
            return admission;
        if (exists("/run/revival-supervision/shutdown") ||
            exists("/run/revival-supervision/maintenance"))
            return 76;
    } else if (flock(handoff,LOCK_EX)<0)
        return 1;
    json_auto_t *rows=queue_read();
    if (!rows)
        return 1;
    struct stat st;
    int staged=staged_file(PREPARED,0600,&st);
    int waiting=staged_file(NEXT_GATE,0644,&st);
    if (staged<0 || waiting<0 || ((staged || waiting) && !json_array_size(rows)))
        return 1;
    bool full=json_array_size(rows)==LIMIT;
    if (submit && full) {
        /* Preserve the admitted FIFO. No old tail may authorize a power
         * transition after an admission failure. A new sample must resync. */
        return publish(OVERFLOW,"sample-required\n",0600) ? 77 : 1;
    }
    if (!sync_input(rows))
        return 1;
    if (!drain && !full) {
        if (!enqueue(rows,submit,key))
            return 1;
        if (submit && (!sync_input(rows) || !remove_runtime(OVERFLOW)))
            return 1;
    }
    if (submit && close(8)<0)
        return 1;
    int rc=try_lock(owner);
    if (rc)
        return full && !drain ? 1 : rc;
    int result=full && !drain ? 1 : 0;
    for (;;) {
        if (!json_array_size(rows)) {
            if (!remove_runtime(PENDING))
                return 1;
            transaction_cut("dequeue");
            /* No lost wakeup: unlock owner before opening admission again. */
            close(owner);
            close(handoff);
            return result;
        }
        json_t *row=json_array_get(rows,0);
        long long id=request_id(row);
        json_auto_t *previous=record_read(RUN "/history",32768,false);
        if (!previous)
            return 1;
        long long ack=json_integer_value(json_object_get(previous,"evaluated_id"));
        /* Only the committed head can survive a crash before dequeue. */
        json_t *receipts=json_object_get(previous,"receipts");
        if (ack<0 || ack>id || (ack && (!json_array_size(receipts) ||
            request_id(json_array_get(receipts,json_array_size(receipts)-1))!=ack)))
            return 1;
        if (staged || id==ack) {
            if (!recover_gate(rows,previous,ack))
                return 1;
            staged=0;
        } else {
            /* Death before PREPARED: no gate was renamed, so discard the
             * unpublished scratch inode and evaluate the queued request. */
            if (waiting && !remove_runtime(NEXT_GATE))
                return 1;
            if (flock(handoff,LOCK_UN)<0)
                return 1;
            now=uptime_seconds();
            capacity_interval=json_integer_value(json_object_get(row,"interval"));
            capacity_warning=(int)json_integer_value(json_object_get(row,"warning"));
            input_frame=json_string_value(json_object_get(row,"input"));
            if (now<0 || !evaluate(handoff,previous,row,json_array_size(rows)==1,&result))
                return 1;
        }
        waiting=0;
        json_decref(rows);
        rows=queue_read();
        if (!rows || request_id(json_array_get(rows,0))!=id ||
            json_array_remove(rows,0) || (json_array_size(rows) && !json_publish(PENDING,rows,0600)))
            return 1;
        if (json_array_size(rows))
            transaction_cut("dequeue");
    }
}

/* Cron and the thermal caller discard stderr. Keep the last failed
 * attempt per source in /run, distinct from an admitted generation. */
static int sampler_lock(int fd)
{
    int rc=try_lock(fd);
    if (!rc)
        return 0;
    const char *role=getenv("REVIVAL_LOCK_ROLE");
    if (geteuid()!=0 || !role)
        return rc;
    const char *roles[]={"health-sample","health-start","health-thermal","events-start","events-sample"};
    for (size_t i=0;i<sizeof(roles)/sizeof(*roles);i++) {
        if (!same(role,roles[i]))
            continue;
        char path[128], record[100];
        snprintf(path,sizeof(path),RUN "/last-skip-%s",role);
        snprintf(record,sizeof(record),"v1 %lld %s %d\n",uptime_seconds(),fd==8 ? "sample" : "raid",rc);
        if (!directory_ready(RUN) || !publish(path,record,0600))
            return 1;
    }
    return rc;
}

int main(int argc,char **argv)
{
    if ((argc==3 || (argc==5 && same(argv[3],"--fixture") && argv[4][0]=='/')) &&
        same(argv[1],"authorize")) {
        if (argc==5)
            fixture=argv[4];
        else if (geteuid()!=0)
            return 2;
        return authorize(argv[2]);
    }
    if (argc==3 && same(argv[1],"try-read-lock") && same(argv[2],"7")) {
        if (!flock(7,LOCK_SH|LOCK_NB))
            return 0;
        return errno==EWOULDBLOCK ? BUSY : 1;
    }
    if (argc==3 && same(argv[1],"try-lock") && (same(argv[2],"8") || same(argv[2],"9")))
        return sampler_lock(argv[2][0]-'0');
    if (argc==2 && same(argv[1],"validate")) {
        struct settings settings;
        return parse_policy(stdin,&settings) ? 0 : 2;
    }
    if (argc==4 && same(argv[2],"--fixture") && argv[3][0]=='/')
        fixture=argv[3];
    else if ((argc==3 || argc==4) && geteuid()==0 && same(argv[1],"evaluate-capacity")) {
        capacity_interval=numeric(argv[2]);
        if (capacity_interval<1 || capacity_interval>60)
            return 2;
        capacity_interval*=60;
        if (argc==4) {
            long long threshold=numeric(argv[3]);
            if (threshold<50 || threshold>CAPACITY_CRITICAL)
                return 2;
            capacity_warning=(int)threshold;
        }
    }
    else if (argc!=2 || geteuid()!=0)
        return 2;
    bool submit=same(argv[1],"submit"), drain=same(argv[1],"drain");
    if (!(same(argv[1],"evaluate") || capacity_interval || submit || drain))
        return 2;
    if (!directory_ready(RUN) || !directory_ready("/run/revival-storage-events"))
        return 1;
    if (submit) {
        struct stat fd,path;
        char sample[PATH_MAX];
        if (!located(sample,sizeof(sample),"/run/revival-storage-health/sample.lock") ||
            fstat(8,&fd) || lstat(sample,&path) || !S_ISREG(fd.st_mode) ||
            fd.st_dev!=path.st_dev || fd.st_ino!=path.st_ino)
            return 1;
        int rc=try_lock(8);
        if (rc)
            return rc;
    }
    return process_requests(submit,drain);
}
