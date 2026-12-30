#define _GNU_SOURCE
#define _FILE_OFFSET_BITS 64
#include <ctype.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <jansson.h>
#include <limits.h>
#include <linux/fs.h>
#include <openssl/sha.h>
#include <openssl/evp.h>
#include <sys/statvfs.h>
#include <pwd.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/random.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#include "../storage-bbl.h"

#ifdef STORAGE_FDISK
#ifdef STORAGE_STATIC_UTIL
#include <blkid.h>
#include <libfdisk.h>
#else
#include <blkid/blkid.h>
#include <libfdisk/libfdisk.h>
#endif
#endif
#ifndef BLKGETDISKSEQ
#define BLKGETDISKSEQ _IOR(0x12, 128, uint64_t)
#endif

#define RUNTIME "/run/revival-storage-layout"
#define STATE "/var/lib/revival-state"
#define RAIDLK "/run/revival-raid-startup.lock"
#define POWERLK "/run/revival-storage-layout-power.lock"
#define PLAN "plan.json"
#define JOB "storage-layout-job.json"
#define HOLD "storage-layout-hold"
#define PENDING "storage-layout-integrity-pending"
#define MANAGED_HELPER "/usr/libexec/revival/storage-layout-managed"
#define VOLUMES_HELPER "/usr/libexec/revival/storage-volumes"
#define REJOIN_HELPER "/usr/libexec/revival/storage-raid-rejoin"
#define ASSEMBLE_HELPER "/usr/libexec/revival/storage-raid-assemble"
#define REPLACE_HELPER "/usr/libexec/revival/storage-raid-replace"
#define MD_SYS "/sys/class/block/md0"
#define DATA_DIR "/srv/revival/data"
#define MAX_DISKS 12
#define MAX_PARTS 128
#define MAX_ARRAYS 12
#define MAX_ARRAY_MEMBERS 16
#define CREATE_MAX_MEMBERS 4
#define MAX_ARRAY_MOUNTPOINTS 4
#define MAX_MOUNTPOINT_SIZE 256
#define SHOW_PARTS 16
#define MIB (1024ULL * 1024)
#define LIMIT 8192

enum rc { OK=0, INVALID=2, CONFLICT, UNAVAILABLE };
enum mode { PARTITION_ONLY, FORMAT_PARTITION, SINGLE_EXT4, RAID1_PAIR, CREATE_PRIMARY_RAID1,
    UNMOUNT_MANAGED, ENABLE_BBL, MOUNT_MANAGED, FORMAT_MANAGED, RECREATE_MANAGED, CREATE_ARRAY,
    REJOIN_MEMBER, ASSEMBLE_DEGRADED, PREPARE_REPLACEMENT, REPLACE_MEMBER, RECONCILE_REPLACEMENT,
    MOUNT_VOLUME, UNMOUNT_VOLUME, FORMAT_VOLUME, RECREATE_VOLUME };
enum managed_state { MANAGED_NONE, MANAGED_UNAVAILABLE, MANAGED_MOUNTED, MANAGED_UNMOUNTED };

static const struct {
    enum mode mode;
    const char *name;
    size_t disks;
    const char *level;
} choices[] = {
    { PARTITION_ONLY, "partition-only", 1, NULL }, { FORMAT_PARTITION, "format-partition", 1, NULL },
    { SINGLE_EXT4, "single-ext4", 1, NULL }, { RAID1_PAIR, "raid1-pair", 2, "raid1" },
    { CREATE_PRIMARY_RAID1, "create-primary-raid1", 2, "raid1" },
    { ENABLE_BBL, "enable-bbl", 0, "raid1" },
    { UNMOUNT_MANAGED, "unmount-managed", 0, NULL }, { MOUNT_MANAGED, "mount-managed", 0, NULL },
    { FORMAT_MANAGED, "format-managed", 0, NULL }, { RECREATE_MANAGED, "recreate-managed", 2, "raid1" },
    { CREATE_ARRAY, "create-raid1-2", 2, "raid1" }, { CREATE_ARRAY, "create-raid1-3", 3, "raid1" },
    { CREATE_ARRAY, "create-raid1-4", 4, "raid1" }, { CREATE_ARRAY, "create-raid10-4", 4, "raid10" },
    { CREATE_ARRAY, "create-raid5-3", 3, "raid5" }, { CREATE_ARRAY, "create-raid5-4", 4, "raid5" },
    { CREATE_ARRAY, "create-raid6-4", 4, "raid6" },
    { CREATE_ARRAY, "create-raid0-2", 2, "raid0" }, { CREATE_ARRAY, "create-raid0-3", 3, "raid0" },
    { CREATE_ARRAY, "create-raid0-4", 4, "raid0" },
    { MOUNT_VOLUME, "mount-volume", 0, NULL }, { UNMOUNT_VOLUME, "unmount-volume", 0, NULL },
    { FORMAT_VOLUME, "format-volume", 0, NULL }, { RECREATE_VOLUME, "recreate-volume", 0, NULL },
};

struct partition {
    char name[20];
    dev_t device;
    unsigned number;
    uint64_t start, size;
};

struct disk {
    char name[12], path[PATH_MAX], model[64], port[20], id[65];
    dev_t device;
    uint64_t sequence, size, logical, physical;
    bool internal, parts_complete, protected;
    const char *reason;
    struct partition *parts;
    size_t count;
};

struct md_array {
    char name[32];
    dev_t device;
    uint64_t sequence;
    json_t *mountpoints;
    bool mounted, mountpoints_truncated;
};

struct inventory {
    struct disk disks[MAX_DISKS];
    size_t count;
    struct md_array arrays[MAX_ARRAYS];
    size_t array_count;
    bool arrays_truncated;
    bool complete, can_write, can_create_volume, physical_controller;
    const char *reason;
    char revision[65];
    char boot[38];
#ifdef STORAGE_FDISK
    enum managed_state managed;
    json_t *volumes;
    const struct disk *members[2];
    char md_uuid[36], fs_uuid[37], managed_mount_id[32];
    unsigned data_views,data_mounts;
    bool integrity_pending, state_verified, managed_mount_rw, managed_owner_rw;
#endif
};

static bool managed_mode(enum mode mode)
{
    return mode>=UNMOUNT_MANAGED && mode<=RECREATE_MANAGED;
}

static bool volume_mode(enum mode mode)
{
    return mode>=MOUNT_VOLUME;
}

#ifdef STORAGE_FDISK
static bool recovery_mode(enum mode mode)
{
    return mode>=REJOIN_MEMBER && mode<=RECONCILE_REPLACEMENT;
}

static bool managed_destructive(enum mode mode)
{
    return mode==FORMAT_MANAGED || mode==RECREATE_MANAGED;
}
#endif

static void finish_response(int code, json_t *json, json_t *display_disks)
{
    if (!json)
        exit(UNAVAILABLE);
    char *message = json_dumps(json, JSON_COMPACT | JSON_ENSURE_ASCII);
    /* Keep the original API budget. Only serialize twice on overflow. */
    if (display_disks && message && strlen(message)>=LIMIT) {
        free(message);
        json_object_del(json,"identify_ports");
        for (size_t i=0;i<json_array_size(display_disks);i++) {
            json_object_del(json_array_get(display_disks,i),"smart_identity");
            json_object_del(json_array_get(display_disks,i),"sata_port");
        }
        message=json_dumps(json,JSON_COMPACT | JSON_ENSURE_ASCII);
    }
    if (!message || strlen(message) >= LIMIT) {
        free(message);
        static const char compact[] = "{\"error\":\"Risposta storage troppo grande.\"}";
        puts(compact);
        exit(UNAVAILABLE);
    }
    puts(message);
    free(message);
    exit(code);
}

static void finish(int code,json_t *json)
{
    finish_response(code,json,NULL);
}

static void reject(int code, const char *message)
{
    finish(code, json_pack("{s:s}", "error", message));
}

static const char *field(json_t *value, const char *key)
{
    return json_string_value(json_object_get(value, key));
}

static bool equals(const char *left, const char *right)
{
    return left && right && !strcmp(left, right);
}

#ifdef STORAGE_FDISK
static enum mode recovery_operation(const char *name)
{
    if (equals(name,"rejoin-member")) return REJOIN_MEMBER;
    if (equals(name,"assemble-degraded")) return ASSEMBLE_DEGRADED;
    if (equals(name,"prepare-replacement")) return PREPARE_REPLACEMENT;
    if (equals(name,"replace-member")) return REPLACE_MEMBER;
    if (equals(name,"reconcile-replacement")) return RECONCILE_REPLACEMENT;
    return PARTITION_ONLY;
}

static bool lower_hex(const char *text, size_t size)
{
    return text && strlen(text) == size && strspn(text, "0123456789abcdef") == size;
}

static bool strict_string(json_t *value, const char *key)
{
    json_t *item = json_object_get(value, key);
    const char *raw = json_string_value(item);
    return raw && json_string_length(item) == strlen(raw);
}

#endif

static void digest(const void *data, size_t size, char out[65])
{
    unsigned char raw[SHA256_DIGEST_LENGTH];
    SHA256(data, size, raw);
    for (size_t i=0; i<sizeof(raw); i++)
        snprintf(out + i*2, 3, "%02x", raw[i]);
}

static bool scalar(const char *dir, const char *name, char *text, size_t length)
{
    char path[PATH_MAX];
    int written = snprintf(path, sizeof(path), "%s/%s", dir, name);
    if (written < 0 || (size_t)written >= sizeof(path))
        return false;
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0)
        return false;
    ssize_t count = read(fd, text, length);
    close(fd);
    if (count <= 1 || (size_t)count >= length || text[count-1] != '\n' ||
        memchr(text, '\0', (size_t)count) || memchr(text, '\n', (size_t)count-1))
        return false;
    text[count-1] = '\0';
    return true;
}

static bool uint_value(const char *text, uint64_t *out)
{
    if (!*text || strspn(text, "0123456789") != strlen(text))
        return false;
    errno = 0;
    unsigned long long number = strtoull(text, NULL, 10);
    if (errno || number > INT64_MAX)
        return false;
    *out = number;
    return true;
}

static bool number(const char *dir, const char *name, uint64_t *value)
{
    char text[48];
    return scalar(dir, name, text, sizeof(text)) && uint_value(text, value);
}

static bool device_id(const char *dir, dev_t *device)
{
    char text[64], extra;
    unsigned int major_no, minor_no;
    if (!scalar(dir, "dev", text, sizeof(text)) ||
        sscanf(text, "%u:%u%c", &major_no, &minor_no, &extra) != 2)
        return false;
    *device = makedev(major_no, minor_no);
    return *device != 0;
}

static bool disk_name(const char *name)
{
    return strlen(name) >= 3 && strlen(name) <= 5 && !memcmp(name, "sd", 2) &&
        strspn(name+2, "abcdefghijklmnopqrstuvwxyz") == strlen(name+2);
}

static bool begins(const char *value, const char *prefix)
{
    return !strncmp(value, prefix, strlen(prefix));
}

static bool has_marvell_controller(const char *parent)
{
    char vendor[16], model[16], driver[PATH_MAX], link[PATH_MAX];
    if (!scalar(parent, "vendor", vendor, sizeof(vendor)) ||
        !scalar(parent, "device", model, sizeof(model)) || strcmp(vendor, "0x11ab") ||
        strcmp(model, "0x7042"))
        return false;
    return snprintf(link, sizeof(link), "%s/driver", parent) < (int)sizeof(link) &&
        realpath(link, driver) && equals(driver, "/sys/bus/pci/drivers/sata_mv");
}

static bool controller_ready(void)
{
    DIR *pci = opendir("/sys/bus/pci/devices");
    if (!pci)
        return false;
    bool found = false;
    struct dirent *entry;
    while ((entry = readdir(pci))) {
        if (entry->d_name[0] == '.')
            continue;
        char path[PATH_MAX];
        if (snprintf(path, sizeof(path), "/sys/bus/pci/devices/%s", entry->d_name) < (int)sizeof(path) &&
            has_marvell_controller(path)) {
            found = true;
            break;
        }
    }
    closedir(pci);
    return found;
}

static bool descendants(const char *sys, const char *directory, bool *present)
{
    char path[PATH_MAX];
    if (snprintf(path, sizeof(path), "%s/%s", sys, directory) >= (int)sizeof(path))
        return false;
    DIR *folder = opendir(path);
    if (!folder)
        return false;
    struct dirent *entry;
    *present = false;
    while ((entry = readdir(folder)))
        if (entry->d_name[0] != '.') {
            *present = true;
            break;
        }
    closedir(folder);
    return true;
}

static bool read_parts(struct disk *disk)
{
    DIR *root = opendir(disk->path);
    if (!root)
        return false;
    struct dirent *entry;
    while ((entry = readdir(root))) {
        const char *name = entry->d_name;
        size_t prefix = strlen(disk->name);
        if (strlen(name) <= prefix || !begins(name, disk->name) ||
            strspn(name+prefix,"0123456789") != strlen(name+prefix))
            continue;
        char location[PATH_MAX];
        uint64_t part, start, size;
        dev_t device;
        if (disk->count >= MAX_PARTS ||
            snprintf(location,sizeof(location),"%s/%s",disk->path,name) >= (int)sizeof(location) ||
            !number(location,"partition",&part) || !part || part > MAX_PARTS ||
            !number(location,"start",&start) || !number(location,"size",&size) ||
            size > INT64_MAX/512 || start > INT64_MAX/512 || !device_id(location,&device)) {
            closedir(root);
            return false;
        }
        struct partition *items = realloc(disk->parts, (disk->count+1)*sizeof(*items));
        if (!items) {
            closedir(root);
            return false;
        }
        disk->parts = items;
        struct partition *child = &disk->parts[disk->count++];
        snprintf(child->name,sizeof(child->name),"%.*s",(int)sizeof(child->name)-1,name);
        child->number = (unsigned)part;
        child->start = start*512;
        child->size = size*512;
        child->device = device;
    }
    closedir(root);
    return true;
}

static int stage_controller(struct disk *disk)
{
    char sys[PATH_MAX];
    strcpy(sys, disk->path);
    bool usb = false, bound = false;
    while (strlen(sys) > strlen("/sys/devices")) {
        char *slash = strrchr(sys, '/');
        if (!slash)
            break;
        if (begins(slash+1,"usb") && isdigit((unsigned char)slash[4]))
            usb = true;
        if (begins(slash+1, "ata") && isdigit((unsigned char)slash[4]) &&
            strspn(slash+4, "0123456789") == strlen(slash+4) &&
            strlen(slash+1) < sizeof(disk->port))
            strcpy(disk->port,slash+1);
        if (has_marvell_controller(sys))
            bound = true;
        *slash = '\0';
    }
#ifdef STORAGE_QEMU_FIXTURE
    /* Release builds exclude the flag. Only scoped virtual SCSI in fixtures. */
    char emu_model[128];
    int fd=open("/sys/firmware/devicetree/base/model",O_RDONLY|O_CLOEXEC);
    ssize_t count=fd<0 ? -1 : read(fd,emu_model,sizeof(emu_model));
    if (fd>=0)
        close(fd);
    if (count>0 && count<(ssize_t)sizeof(emu_model) && emu_model[count-1]=='\0' &&
        (strstr(emu_model,"Versatile") || strstr(emu_model,"versatile")) &&
        strstr(disk->model,"QEMU HARDDISK") && !usb && !equals(disk->name,"sda"))
        return 1;
#endif
    return !usb && bound && disk->port[0];
}

static void clean_model(struct disk *disk)
{
    char value[128];
    if (!scalar(disk->path,"device/model",value,sizeof(value)))
        return;
    size_t end = strlen(value);
    while (end && value[end-1]==' ')
        value[--end]='\0';
    for (size_t i=0; i<end; i++)
        if ((unsigned char)value[i]<32 || (unsigned char)value[i]>126)
            value[i]='?';
    snprintf(disk->model,sizeof(disk->model),"%.*s",(int)sizeof(disk->model)-1,value);
}

static bool read_disk(const char *name, const char *boot, struct disk *disk)
{
    snprintf(disk->name,sizeof(disk->name),"%s",name);
    char link[PATH_MAX], identity[PATH_MAX+256];
    int length = snprintf(link,sizeof(link),"/sys/block/%s",name);
    uint64_t sectors;
    if (length < 0 || (size_t)length >= sizeof(link) || !realpath(link,disk->path) ||
        !begins(disk->path,"/sys/devices/") || !device_id(disk->path,&disk->device) ||
        !number(disk->path,"diskseq",&disk->sequence) || !number(disk->path,"size",&sectors) ||
        !number(disk->path,"queue/logical_block_size",&disk->logical) ||
        !number(disk->path,"queue/physical_block_size",&disk->physical) ||
        sectors > INT64_MAX/512)
        return false;
    disk->size=sectors*512;
    clean_model(disk);
    disk->internal = stage_controller(disk);
    disk->parts_complete = read_parts(disk);
    length = snprintf(identity,sizeof(identity),"%s|%ju|%ju|%ju|%s",boot,
        (uintmax_t)disk->device,(uintmax_t)disk->sequence,(uintmax_t)disk->size,disk->path);
    if (length<0 || (size_t)length>=sizeof(identity))
        return false;
    digest(identity,(size_t)length,disk->id);
    return true;
}

static bool disk_matches_dev(const struct disk *disk, dev_t target)
{
    if (disk->device==target)
        return true;
    for (size_t i=0;i<disk->count;i++)
        if (disk->parts[i].device==target)
            return true;
    return false;
}

static bool inspect_holders(struct disk *disk)
{
    bool active;
    if (!descendants(disk->path,"holders",&active) || active)
        return false;
    for (size_t i=0; i<disk->count;i++) {
        char partition[PATH_MAX];
        if (snprintf(partition,sizeof(partition),"%s/%s",disk->path,disk->parts[i].name)>=(int)sizeof(partition) ||
            !descendants(partition,"holders",&active) || active)
            return false;
    }
    return true;
}

static struct md_array *array_for_mount(struct inventory *inv,dev_t device)
{
    bool md_partition_possible=false;
    for (size_t i=0;i<inv->array_count;i++) {
        struct md_array *array=&inv->arrays[i];
        if (array->device==device)
            return array;
        if (major(array->device)==major(device))
            md_partition_possible=true;
    }
    if (!md_partition_possible)
        return NULL;
    /* A partition on a partitionable MD device has its own minor number. */
    char link[64], path[PATH_MAX];
    snprintf(link,sizeof(link),"/sys/dev/block/%u:%u",major(device),minor(device));
    if (!realpath(link,path) || !begins(path,"/sys/devices/virtual/block/"))
        return NULL;
    *strrchr(path,'/')='\0';
    const char *parent=strrchr(path,'/')+1;
    for (size_t i=0;i<inv->array_count;i++)
        if (equals(inv->arrays[i].name,parent))
            return &inv->arrays[i];
    return NULL;
}

static void add_array_mount(struct md_array *array,const char *mount)
{
    array->mounted=true;
    char path[MAX_MOUNTPOINT_SIZE];
    size_t len=0;
    for (;*mount && len+1<sizeof(path);mount++) {
        if (*mount=='\\' && strspn(mount+1,"01234567")>=3) {
            unsigned int byte=(unsigned int)(mount[1]-'0')*64+(unsigned int)(mount[2]-'0')*8+(unsigned int)(mount[3]-'0');
            if (!byte || byte>255) {
                array->mountpoints_truncated=true;
                return;
            }
            path[len++]=(char)byte;
            mount+=3;
        } else {
            path[len++]=*mount;
        }
    }
    path[len]='\0';
    if (*mount || path[0]!='/') {
        array->mountpoints_truncated=true;
        return;
    }
    for (size_t i=0;i<json_array_size(array->mountpoints);i++)
        if (equals(path,json_string_value(json_array_get(array->mountpoints,i))))
            return;
    if (json_array_size(array->mountpoints)>=MAX_ARRAY_MOUNTPOINTS ||
        json_array_append_new(array->mountpoints,json_string(path))<0)
        array->mountpoints_truncated=true;
}

static bool mark_mounts(struct inventory *inv)
{
    FILE *stream = fopen("/proc/self/mountinfo","re");
    if (!stream) {
        inv->arrays_truncated|=inv->array_count>0;
        return false;
    }
    char *line=NULL, *pos;
    size_t cap=0;
    bool root_found=false, result=true;
#ifdef STORAGE_FDISK
    dev_t md_device=0;
    bool md_present=device_id(MD_SYS,&md_device);
#endif
    while (getline(&line,&cap,stream)>=0) {
        unsigned int major_no, minor_no;
        pos = line;
        char *mount_id=strsep(&pos," ");
        (void)strsep(&pos," ");
        char *device = strsep(&pos," ");
        char *source_root=strsep(&pos," ");
        char *mount = strsep(&pos," ");
        if (!device || !mount || sscanf(device,"%u:%u",&major_no,&minor_no)!=2) {
            result=false;
            break;
        }
        dev_t dev=makedev(major_no,minor_no);
        struct md_array *array=array_for_mount(inv,dev);
        if (array)
            add_array_mount(array,mount);
#ifdef STORAGE_FDISK
        if (equals(mount,DATA_DIR) || begins(mount,DATA_DIR "/") || (md_present && dev==md_device)) {
            inv->data_views++;
            if (equals(mount,DATA_DIR))
                inv->data_mounts++;
            if (md_present && dev==md_device && equals(mount,DATA_DIR) && equals(source_root,"/") &&
                mount_id && strspn(mount_id,"0123456789")==strlen(mount_id) &&
                strlen(mount_id)<sizeof(inv->managed_mount_id) && pos && strstr(pos," - ext4 ")) {
                strcpy(inv->managed_mount_id,mount_id);
                inv->managed_mount_rw=begins(pos,"rw ") || begins(pos,"rw,");
            }
        }
#else
        (void)mount_id;
        (void)source_root;
#endif
        bool root = equals(mount,"/") || equals(mount,STATE);
        for (size_t i=0;i<inv->count;i++) {
            struct disk *disk=&inv->disks[i];
            if (disk_matches_dev(disk,dev)) {
                disk->protected=true;
                if (equals(mount,"/"))
                    root_found=true;
                disk->reason=root ? "system" : disk->reason ? disk->reason : "mounted";
            }
        }
    }
    result = result && !ferror(stream);
    if (!result)
        for (size_t i=0;i<inv->array_count;i++)
            inv->arrays[i].mountpoints_truncated=true;
    free(line);
    fclose(stream);
    return result && root_found;
}

#ifdef STORAGE_FDISK
static bool swap_idle(void)
{
    FILE *fp=fopen("/proc/swaps","re");
    if (!fp)
        return false;
    char line[1024];
    bool empty = fgets(line,sizeof(line),fp) && !fgets(line,sizeof(line),fp) && !ferror(fp);
    fclose(fp);
    return empty;
}

static bool foreign_md(void)
{
    DIR *root=opendir("/sys/block");
    if (!root)
        return true;
    bool exists=false;
    for (;;) {
        errno=0;
        const struct dirent *entry=readdir(root);
        if (!entry) {
            exists=errno!=0;
            break;
        }
        if (entry->d_name[0]=='.')
            continue;
        char path[sizeof(entry->d_name)+4];
        snprintf(path,sizeof(path),"%s/md",entry->d_name);
        struct stat status;
        if (fstatat(dirfd(root),path,&status,AT_SYMLINK_NOFOLLOW)==0) {
            if (!S_ISDIR(status.st_mode))
                continue;
        } else if (errno==ENOENT) {
            continue;
        }
        /* Preserve the storage guard for every MD device, including md_name. */
        exists=true;
        break;
    }
    closedir(root);
    return exists;
}

#endif

static bool owned_file(int fd, mode_t type, mode_t mode, off_t max)
{
    struct stat st;
    return fstat(fd,&st)==0 && (st.st_mode&S_IFMT)==type && (st.st_mode&07777)==mode &&
        st.st_uid==0 && st.st_gid==0 && (type==S_IFDIR || (st.st_nlink==1 && st.st_size<=max));
}

#ifdef STORAGE_FDISK
static int directory(const char *path, bool create)
{
    if (create && mkdir(path,0700)!=0 && errno!=EEXIST)
        return -1;
    int fd=open(path,O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_DIRECTORY);
    if (fd<0)
        return -1;
    if (!owned_file(fd,S_IFDIR,0700,0)) {
        close(fd);
        errno=EPERM;
        return -1;
    }
    return fd;
}

static int run(const char *const args[], int capture, unsigned seconds)
{
    pid_t pid=fork();
    if (pid<0)
        return -1;
    if (!pid) {
        int null=open("/dev/null",O_RDWR|O_CLOEXEC);
        if (null<0 || dup2(null,0)<0 || dup2(capture>=0 ? capture : null,1)<0 || dup2(null,2)<0)
            _exit(125);
        char timeout[20];
        snprintf(timeout,sizeof(timeout),"%u",seconds);
        const char *argv[32]={"busybox","timeout","-k","3",timeout};
        for (size_t i=0; args[i];i++) {
            if (i+6>=sizeof(argv)/sizeof(*argv))
                _exit(125);
            argv[5+i]=args[i];
        }
        char *const env[]={"PATH=/sbin:/bin:/usr/sbin:/usr/bin","LC_ALL=C",NULL};
        execve("/bin/busybox",(char *const *)argv,env);
        _exit(127);
    }
    int status;
    while(waitpid(pid,&status,0)<0)
        if(errno!=EINTR) return -1;
    return WIFEXITED(status) ? WEXITSTATUS(status) : -1;
}

static bool p2_verified(void)
{
    const char *const args[]={"/usr/sbin/revival-state","require",NULL};
    return run(args,-1,5)==0;
}

static bool thermal_ready(void)
{
    const char *const args[]={"/usr/sbin/revival-thermal","ready",NULL};
    return run(args,-1,5)==0;
}

static bool protected_policy(void)
{
    static const char *const policies[]={
        STATE "/raid-startup",STATE "/raid-write",STATE "/raid-write-autostart",
        STATE "/" HOLD,STATE "/" PENDING,
        STATE "/rtorrent-raid","/run/revival-raid-startup.owner","/run/revival-raid-write.owner",
        NULL,
    };
    struct stat st;
    for (size_t index=0;policies[index];index++)
        if (lstat(policies[index],&st)==0 || errno!=ENOENT)
            return true;
    return false;
}

static bool path_present(const char *path)
{
    struct stat status;
    return lstat(path,&status)==0 || errno!=ENOENT;
}

static void recovery_intent(char path[128],const char *target)
{
    snprintf(path,128,STATE "/storage-raid-replacement-%s",target);
}

static bool replacement_pending(const char *target)
{
    char path[128];
    recovery_intent(path,target);
    return path_present(path);
}

static bool primary_slot_free(void)
{
    if (path_present(MD_SYS))
        return false;
    if (!foreign_md())
        return true;
    const char *const command[]={VOLUMES_HELPER,"check-primary",NULL};
    return run(command,-1,10)==0;
}

static bool read_private_line(const char *path,char *buffer,size_t length,bool allow_more)
{
    int fd=open(path,O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);
    if (fd<0)
        return false;
    ssize_t count=owned_file(fd,S_IFREG,0600,4096) ? read(fd,buffer,length-1) : -1;
    close(fd);
    if (count<=1 || memchr(buffer,'\0',(size_t)count))
        return false;
    buffer[count]='\0';
    char *end=strchr(buffer,'\n');
    if (!end || (!allow_more && end!=buffer+count-1))
        return false;
    *end='\0';
    return true;
}

static json_t *read_volumes(void)
{
    if (!path_present(STATE "/storage-volumes"))
        return json_array();
    int captured=memfd_create("revival-volumes",MFD_CLOEXEC);
    if (captured<0)
        return NULL;
    const char *const command[]={VOLUMES_HELPER,"list",NULL};
    char reply[LIMIT];
    ssize_t size=run(command,captured,5)==0 && lseek(captured,0,SEEK_SET)==0 ?
        read(captured,reply,sizeof(reply)) : -1;
    close(captured);
    json_auto_t *result=size>0 && size<(ssize_t)sizeof(reply) ?
        json_loadb(reply,(size_t)size,JSON_REJECT_DUPLICATES,NULL) : NULL;
    json_t *volumes=json_object_get(result,"volumes");
    return json_is_array(volumes) ? json_incref(volumes) : NULL;
}

#endif

static bool uuid_text(const char *text,bool raid)
{
    size_t count=raid ? 35 : 36;
    if (strlen(text)!=count)
        return false;
    for (size_t i=0;i<count;i++) {
        bool divider=i==8 || (raid ? (i==17 || i==26) : (i==13 || i==18 || i==23));
        if (divider ? text[i]!=(raid ? ':' : '-') : !strchr("0123456789abcdef",text[i]))
            return false;
    }
    return true;
}

static bool native_array_uuid(const char *path,char uuid[40])
{
    return scalar(path,"md/uuid",uuid,40) && uuid_text(uuid,false) && strspn(uuid,"0-")!=strlen(uuid);
}

struct sync_progress {
    uint64_t completed,total,speed;
};

struct boot_sync_sample {
    struct sync_progress progress;
    char uuid[37];
};

static bool sync_count(const char *path,uint64_t *completed,uint64_t *total)
{
    char text[48];
    if (!scalar(path,"md/sync_completed",text,sizeof(text)))
        return false;
    char *separator=strstr(text," / ");
    if (!separator)
        return false;
    *separator='\0';
    return uint_value(text,completed) && uint_value(separator+3,total) && *total>0 && *completed<=*total;
}

static bool md_sync_progress(const char *path,const struct md_array *array,const char *uuid,
    const char *action,struct sync_progress *progress)
{
    if (!uuid || !(equals(action,"resync") || equals(action,"recover")))
        return false;
    char current_action[32], current_uuid[40];
    if (!scalar(path,"md/sync_action",current_action,sizeof(current_action)) || !equals(current_action,action))
        return false;

    struct sync_progress sample={0};
    uint64_t start,total;
    if (sync_count(path,&start,&total)) {
        uint64_t speed=0, completed,end_total;
        number(path,"md/sync_speed",&speed);
        /* Even the combined bandwidth of the supported SATA links is below 4 GiB/s.
         * Ignore implausible rates, including wraps of the ARM kernel's speed counter. */
        if (speed>4*1024*1024)
            speed=0;
        /* Bound the speed reading by two coherent snapshots of the same counters. */
        if (sync_count(path,&completed,&end_total) && end_total==total && completed>=start) {
            char limit[48];
            uint64_t max;
            /* A sync_max checkpoint can pause an otherwise active operation. */
            if (speed && (!scalar(path,"md/sync_max",limit,sizeof(limit)) ||
                !(equals(limit,"max") || (uint_value(limit,&max) && max>=end_total))))
                speed=0;
            sample=(struct sync_progress){completed,total,speed};
        }
    }

    dev_t device;
    uint64_t sequence;
    if (!scalar(path,"md/sync_action",current_action,sizeof(current_action)) || !equals(current_action,action) ||
        !native_array_uuid(path,current_uuid) || !equals(current_uuid,uuid) ||
        !device_id(path,&device) || device!=array->device ||
        !number(path,"diskseq",&sequence) || sequence!=array->sequence)
        return false;
    *progress=sample;
    return true;
}

static json_t *sync_percent(const struct sync_progress *progress)
{
    if (!progress->total)
        return json_null();
    unsigned low=0, high=100;
    while (low<high) {
        unsigned middle=(low+high+1)/2;
        /* Compare against ceil(total * middle / 100) without overflowing. */
        uint64_t threshold=(progress->total/100)*middle + ((progress->total%100)*middle+99)/100;
        if (progress->completed>=threshold)
            low=middle;
        else
            high=middle-1;
    }
    return json_integer(low);
}

static json_t *sync_eta(const struct sync_progress *progress)
{
    if (!progress->total || progress->completed>=progress->total || !progress->speed)
        return json_null();
    /* MD exposes 512-byte sectors and integer KiB/s. Round seconds up. */
    uint64_t remaining=progress->total-progress->completed;
    uint64_t kib=remaining/2;
    uint64_t seconds=kib/progress->speed + (kib%progress->speed!=0 || remaining%2!=0);
    return json_integer((json_int_t)seconds);
}

#ifdef STORAGE_FDISK
static bool canonical_raid_uuid(const char *registered,char uuid[37])
{
    if (!registered || !uuid_text(registered,true))
        return false;
    unsigned digits=0;
    for (const char *c=registered;*c;c++) {
        if (*c==':') continue;
        if (digits==8 || digits==12 || digits==16 || digits==20) *uuid++='-';
        *uuid++=*c;
        digits++;
    }
    *uuid='\0';
    return true;
}

static bool matching_uuid(const char *actual,const char *expected)
{
    if (!actual)
        return false;
    size_t digits=0;
    while (*actual && *expected) {
        if (*actual==':' || *actual=='-') {
            actual++;
            continue;
        }
        if (*expected==':' || *expected=='-') {
            expected++;
            continue;
        }
        if (tolower((unsigned char)*actual++)!=*expected++)
            return false;
        digits++;
    }
    return digits==32 && !*actual && !*expected;
}

static bool managed_owner(const struct inventory *inv,bool *write_owner)
{
    char line[256], seq[24], dev[24], md[36], fs[37], mount_id[32], extra;
    char live_seq[24], live_dev[24], live_uuid[40];
    if (inv->data_mounts!=1 || !inv->managed_mount_id[0] ||
        !scalar(MD_SYS,"diskseq",live_seq,sizeof(live_seq)) || !scalar(MD_SYS,"dev",live_dev,sizeof(live_dev)))
        return false;
    bool write=path_present("/run/revival-raid-write.owner");
    if (write) {
        if (!read_private_line("/run/revival-raid-write.owner",line,sizeof(line),false) ||
            sscanf(line,"%23s %23s %35s %36s %31s %c",seq,dev,md,fs,mount_id,&extra)!=5 ||
            !equals(fs,inv->fs_uuid))
            return false;
    } else if (!read_private_line("/run/revival-raid-startup.owner",line,sizeof(line),false) ||
        sscanf(line,"%23s %23s %35s %31s %c",seq,dev,md,mount_id,&extra)!=4)
        return false;
    bool matches=equals(live_seq,seq) && equals(live_dev,dev) && equals(inv->md_uuid,md) &&
        equals(inv->managed_mount_id,mount_id) &&
        (!native_array_uuid(MD_SYS,live_uuid) || matching_uuid(live_uuid,md));
    if (matches && write_owner)
        *write_owner=write;
    return matches;
}

static void managed_online_members(struct inventory *inv)
{
    DIR *slaves=opendir(MD_SYS "/slaves");
    if (!slaves)
        return;
    const struct disk *members[2]={0};
    size_t detected=0;
    struct dirent *entry;
    while ((entry=readdir(slaves))) {
        if (entry->d_name[0]=='.')
            continue;
        if (detected>=2) {
            detected++;
            break;
        }
        for (size_t i=0;i<inv->count;i++) {
            const struct disk *disk=&inv->disks[i];
            for (size_t j=0;disk->internal && j<disk->count;j++)
                if (disk->parts[j].number==3 && equals(entry->d_name,disk->parts[j].name))
                    members[detected]=disk;
        }
        detected++;
    }
    closedir(slaves);
    if (detected==2 && members[0] && members[1] && members[0]!=members[1]) {
        inv->members[0]=members[0];
        inv->members[1]=members[1];
    }
}

static void managed_read(struct inventory *inv)
{
    char line[512], mode[16], serial_a[65], serial_b[65], extra;
    if (!read_private_line(STATE "/raid-startup",line,sizeof(line),false) ||
        sscanf(line,"%15s %35s %36s %64s %64s %c",mode,inv->md_uuid,inv->fs_uuid,serial_a,serial_b,&extra)!=5 ||
        !equals(mode,"readonly") || !uuid_text(inv->md_uuid,true) || !uuid_text(inv->fs_uuid,false) ||
        equals(serial_a,serial_b)) {
        inv->md_uuid[0]=inv->fs_uuid[0]='\0';
        return;
    }
    inv->managed=MANAGED_UNAVAILABLE;
    inv->integrity_pending=path_present(STATE "/" PENDING);
    if (!inv->complete || !swap_idle() || !(inv->state_verified=p2_verified()))
        return;
    if (managed_owner(inv,&inv->managed_owner_rw)) {
        inv->managed=MANAGED_MOUNTED;
        managed_online_members(inv);
        return;
    }
    if (inv->data_views || !primary_slot_free() || !read_private_line(STATE "/" HOLD,line,sizeof(line),true))
        return;
    char md[36], fs[37], boot[38], names[2][12], sequence[2][24];
    if (sscanf(line,"%35s %36s %37s %11s %23s %11s %23s %c",md,fs,boot,
        names[0],sequence[0],names[1],sequence[1],&extra)!=7 ||
        !equals(md,inv->md_uuid) || !equals(fs,inv->fs_uuid))
        return;
    inv->managed=MANAGED_UNMOUNTED;
    if (!equals(boot,inv->boot) || equals(names[0],names[1]))
        return;
    for (size_t i=0;i<2;i++) {
        uint64_t expected;
        if (!uint_value(sequence[i],&expected))
            continue;
        for (size_t j=0;j<inv->count;j++) {
            const struct disk *disk=&inv->disks[j];
            if (disk->internal && !disk->protected && disk->sequence==expected && equals(disk->name,names[i]))
                inv->members[i]=disk;
        }
    }
}

#endif

static int compare_disk(const void *a,const void *b)
{
    const struct disk *da=a,*db=b;
    return strcmp(da->name,db->name);
}

static int compare_part(const void *a,const void *b)
{
    const struct partition *pa=a,*pb=b;
    return (pa->number>pb->number)-(pa->number<pb->number);
}

static int compare_arrays(const void *a,const void *b)
{
    const struct md_array *aa=a,*ab=b;
    return strcmp(aa->name,ab->name);
}

static void read_array(struct inventory *inv,const char *name)
{
    if (name[0]=='.' || strlen(name)>=sizeof(inv->arrays[0].name))
        return;
    char path[64];
    snprintf(path,sizeof(path),"/sys/block/%s",name);
    char state[32];
    if (!scalar(path,"md/array_state",state,sizeof(state)) || equals(state,"clear"))
        return;
    if (inv->array_count>=MAX_ARRAYS) {
        inv->arrays_truncated=true;
        return;
    }
    struct md_array *array=&inv->arrays[inv->array_count];
    if (!device_id(path,&array->device) || !number(path,"diskseq",&array->sequence) ||
        !(array->mountpoints=json_array())) {
        inv->arrays_truncated=true;
        return;
    }
    strcpy(array->name,name);
    inv->array_count++;
}

static json_t *current_job(const struct inventory *inv);

static void inventory_read(struct inventory *inv,json_t **job)
{
    if (!scalar("/proc/sys/kernel/random","boot_id",inv->boot,sizeof(inv->boot)))
        reject(UNAVAILABLE,"Boot ID non disponibile.");
    /* A completed job must not be paired with an inventory read before its writes. */
    if (job)
        *job=current_job(inv);
    DIR *root=opendir("/sys/block");
    if (!root)
        reject(UNAVAILABLE,"Inventario kernel non disponibile.");
    inv->complete=true;
    inv->physical_controller=controller_ready();
    struct dirent *entry;
    while ((entry=readdir(root))) {
        if (!disk_name(entry->d_name)) {
            read_array(inv,entry->d_name);
            continue;
        }
        if (inv->count>=MAX_DISKS) {
            inv->complete=false;
            continue;
        }
        struct disk *disk=&inv->disks[inv->count];
        if (!read_disk(entry->d_name,inv->boot,disk)) {
            free(disk->parts);
            memset(disk,0,sizeof(*disk));
            inv->complete=false;
            continue;
        }
        inv->count++;
    }
    closedir(root);
    qsort(inv->disks,inv->count,sizeof(struct disk),compare_disk);
    qsort(inv->arrays,inv->array_count,sizeof(struct md_array),compare_arrays);
    bool mounted=mark_mounts(inv);
    for (size_t i=0;i<inv->count;i++) {
        struct disk *disk=&inv->disks[i];
        qsort(disk->parts,disk->count,sizeof(struct partition),compare_part);
        uint64_t ro;
        if (!disk->parts_complete || !disk->internal || !inspect_holders(disk) ||
            !number(disk->path,"ro",&ro) || ro!=0 || !mounted) {
            disk->protected=true;
            if (!disk->reason)
                disk->reason = !disk->internal ? "outside_internal_sata" : "in_use_or_unverified";
        }
    }
#ifdef STORAGE_FDISK
    if (!inv->complete || !mounted)
        inv->reason="inventory_unverified";
    else if (protected_policy())
        inv->reason="existing_data_policy";
    else if (foreign_md() || !swap_idle())
        inv->reason="active_md_or_swap";
    else if (!p2_verified())
        inv->reason="state_unverified";
    else
        inv->can_write=inv->state_verified=true;
    if (equals(inv->reason,"existing_data_policy"))
        managed_read(inv);
    inv->volumes=read_volumes();
    size_t empty=0;
    for (size_t i=0;inv->complete && mounted && inv->volumes && json_array_size(inv->volumes)<2 &&
        i<inv->count;i++) {
        const struct disk *disk=&inv->disks[i];
        if (!disk->protected && disk->count==0 && ++empty==2 && access(VOLUMES_HELPER,X_OK)==0) {
            inv->can_create_volume=inv->state_verified || (swap_idle() && p2_verified());
            break;
        }
    }
#else
    inv->reason="partition_tools_unavailable";
#endif
    json_auto_t *rows=json_array();
    for (size_t i=0;i<inv->count;i++) {
        const struct disk *disk=&inv->disks[i];
        json_t *parts=json_array();
        for (size_t j=0;j<disk->count;j++)
            json_array_append_new(parts,json_pack("[i,I,I,I]",(int)disk->parts[j].number,
                (json_int_t)disk->parts[j].start,(json_int_t)disk->parts[j].size,
                (json_int_t)disk->parts[j].device));
        json_array_append_new(rows,json_pack("[s,b,o]",disk->id,disk->protected,parts));
    }
    json_auto_t *signature=json_pack("[s,b,b,O]",inv->boot,inv->can_write,inv->can_create_volume,rows);
    json_t *arrays=json_array();
    for (size_t i=0;i<inv->array_count;i++) {
        const struct md_array *array=&inv->arrays[i];
        json_array_append_new(arrays,json_pack("[s,I,I,O,b]",array->name,(json_int_t)array->device,
            (json_int_t)array->sequence,array->mountpoints,array->mountpoints_truncated));
    }
    json_array_append_new(signature,arrays);
#ifdef STORAGE_FDISK
    json_array_append(signature,inv->volumes ? inv->volumes : json_null());
    json_array_append_new(signature,json_pack("[i,s,s,s,b,s,s]",(int)inv->managed,inv->md_uuid,inv->fs_uuid,
        inv->managed_mount_id,inv->integrity_pending,inv->members[0] ? inv->members[0]->id : "",
        inv->members[1] ? inv->members[1]->id : ""));
#endif
    char *encoded=json_dumps(signature,JSON_COMPACT|JSON_SORT_KEYS);
    if (!encoded)
        reject(UNAVAILABLE,"Revisione storage non disponibile.");
    digest(encoded,strlen(encoded),inv->revision);
    free(encoded);
}

#ifdef STORAGE_FDISK
static const struct disk *find_disk(const struct inventory *inv,const char *id)
{
    if (!lower_hex(id,64))
        return NULL;
    for (size_t i=0;i<inv->count;i++)
        if (equals(inv->disks[i].id,id))
            return &inv->disks[i];
    return NULL;
}

#endif

static bool supported_geometry(const struct disk *disk)
{
    return (disk->logical==512 || disk->logical==4096) && disk->physical>=disk->logical &&
        MIB%disk->physical==0 && disk->size>=32*MIB && disk->size%disk->logical==0;
}

static bool supported_partition(const struct partition *part)
{
    return part && part->size>=16*MIB;
}

static uint64_t partition_capacity(const struct disk *disk)
{
    return ((disk->size-MIB)/MIB)*MIB-MIB;
}

static json_t *disk_json(const struct disk *disk,size_t limit)
{
    json_t *parts=json_array();
    for (size_t i=0;i<disk->count && i<limit;i++) {
        const struct partition *p=&disk->parts[i];
        json_array_append_new(parts,json_pack("{s:i,s:I,s:I}","number",(int)p->number,
            "start_bytes",(json_int_t)p->start,"size_bytes",(json_int_t)p->size));
    }
    json_t *reason=disk->reason ? json_string(disk->reason) : json_null();
    char device[24];
    snprintf(device,sizeof(device),"/dev/%s",disk->name);
    return json_pack("{s:s,s:s,s:s,s:s,s:I,s:I,s:I,s:o,s:o,s:b,s:b}",
        "id",disk->id,"device",device,"port",disk->port,"model",disk->model,
        "size_bytes",(json_int_t)disk->size,"logical_sector_bytes",(json_int_t)disk->logical,
        "physical_sector_bytes",(json_int_t)disk->physical,"protection",reason,
        "partitions",parts,"partitions_complete",disk->parts_complete && disk->count<=limit,
        "internal",disk->internal);
}

static json_t *load_record(int dir,const char *name)
{
    if (dir<0)
        return NULL;
    int fd=openat(dir,name,O_RDONLY|O_NOFOLLOW|O_CLOEXEC|O_NONBLOCK);
    if (fd<0)
        return NULL;
    json_t *value=NULL;
    if (owned_file(fd,S_IFREG,0600,LIMIT)) {
        json_error_t error;
        value=json_loadfd(fd,JSON_REJECT_DUPLICATES,&error);
    }
    close(fd);
    return value;
}

static json_t *current_job(const struct inventory *inv)
{
    int dir=open(STATE,O_RDONLY|O_NOFOLLOW|O_DIRECTORY|O_CLOEXEC);
    json_auto_t *record=load_record(dir,JOB);
    if (dir>=0)
        close(dir);
    if (!record)
        return json_null();

    const char *phase=field(record,"phase"), *message=field(record,"message");
    json_int_t pid=json_integer_value(json_object_get(record,"pid"));
    if (!equals(phase,"prepared") && !equals(phase,"partial") &&
        (!equals(field(record,"boot"),inv->boot) || pid<=1 || pid>INT_MAX ||
        (kill((pid_t)pid,0)<0 && errno==ESRCH))) {
        phase="partial";
        message="Operazione interrotta. Ispezionare le firme prima di intervenire.";
    }
    json_t *job=json_pack("{s:s,s:s,s:s,s:s}","id",field(record,"id"),"phase",phase,
        "mode",field(record,"mode"),"message",message);
    if (!job)
        return json_null();
    static const char *const ids[]={"filesystem_uuid","array_uuid","failed_stage","bbl",NULL};
    for (size_t i=0;ids[i];i++)
        if (field(record,ids[i]))
            json_object_set(job,ids[i],json_object_get(record,ids[i]));
    return job;
}

#ifdef STORAGE_FDISK
static size_t choice_index(const char *name)
{
    for (size_t i=0;i<sizeof(choices)/sizeof(*choices);i++)
        if (equals(name,choices[i].name))
            return i;
    return sizeof(choices)/sizeof(*choices);
}

#endif

static bool structural_candidate(const struct disk *disk,enum mode mode)
{
    if (disk->protected || !supported_geometry(disk))
        return false;
    if (mode!=FORMAT_PARTITION)
        return disk->count==0;
    for (size_t i=0;i<disk->count;i++)
        if (supported_partition(&disk->parts[i]))
            return true;
    return false;
}

#ifdef STORAGE_FDISK
static const struct partition *find_part(const struct disk *disk,unsigned number);

static bool media_check_available(void)
{
    return access("/sbin/badblocks",X_OK)==0 || access("/usr/sbin/badblocks",X_OK)==0;
}

static bool personality_loaded(const char *level)
{
    FILE *mdstat=fopen("/proc/mdstat","re");
    if (!mdstat)
        return false;
    char line[192],pattern[24];
    snprintf(pattern,sizeof(pattern),"[%s]",level);
    bool loaded=fgets(line,sizeof(line),mdstat) && begins(line,"Personalities : ") && strstr(line,pattern);
    fclose(mdstat);
    return loaded;
}

/* Inventory is passive. Only boot and explicit operations may load modules.
 * A successful modprobe alone does not establish support for this level. */
static bool personality_available(const char *level,bool activate)
{
    const char *module;
    if (equals(level,"raid0") || equals(level,"raid1") || equals(level,"raid10"))
        module=level;
    else if (equals(level,"raid5") || equals(level,"raid6"))
        module="raid456";
    else
        return false;
    if (personality_loaded(level))
        return true;
    const char *const command[]={"/sbin/modprobe",module,NULL};
    return activate && run(command,-1,20)==0 && personality_loaded(level);
}

static bool boot_owned(const char *id)
{
    char path[96];
    if (!id || (!equals(id,"primary") && !uuid_text(id,false)))
        return false;
    snprintf(path,sizeof(path),"/run/revival-boot-%s.owner",id);
    return path_present(path);
}

static const char *volume_capability(const struct inventory *inv,json_t *volume,enum mode mode,bool thermal,bool activate)
{
    if (!inv->complete || !json_is_object(volume) || access(VOLUMES_HELPER,X_OK)<0)
        return "managed_tools_unavailable";
    if (json_is_true(json_object_get(volume,"pending")) || boot_owned(field(volume,"id")))
        return "managed_recovery_required";
    const char *target=field(volume,"id");
    if ((mode==UNMOUNT_VOLUME || mode==FORMAT_VOLUME || mode==RECREATE_VOLUME) &&
        (!target || !uuid_text(target,false) || replacement_pending(target)))
        return "managed_recovery_required";
    json_t *mount_status=json_object_get(volume,"mounted");
    if (!json_is_boolean(mount_status))
        return "identity_unavailable";
    bool mounted=json_is_true(mount_status);
    if (mode==UNMOUNT_VOLUME)
        return mounted ? NULL : "managed_not_mounted";
    if (mounted)
        return "managed_unmount_required";
    if (!personality_available(field(volume,"level"),activate))
        return "raid_personality_unavailable";
    if (mode==MOUNT_VOLUME)
        return NULL;
    if (mode==RECREATE_VOLUME && !json_is_true(json_object_get(volume,"recreate_supported")))
        return "managed_tools_unavailable";
    if (!thermal)
        return "thermal_readiness_required";
    if (access("/sbin/mke2fs",X_OK)<0 || access("/sbin/e2fsck",X_OK)<0)
        return "filesystem_tools_unavailable";
    return NULL;
}

static json_t *volume_status(const struct inventory *inv,bool thermal)
{
    json_t *list=json_deep_copy(inv->volumes);
    size_t index;
    json_t *volume;
    json_array_foreach(list,index,volume) {
        json_t *operations=json_array();
        for (size_t i=0;i<sizeof(choices)/sizeof(*choices);i++) {
            enum mode mode=choices[i].mode;
            if (!volume_mode(mode))
                continue;
            const char *reason=volume_capability(inv,volume,mode,thermal,false);
            if (mode==RECREATE_VOLUME && equals(reason,"managed_tools_unavailable"))
                continue;
            json_t *choice=json_pack("{s:s,s:b,s:o,s:i,s:s,s:[]}","mode",choices[i].name,
                "available",!reason,"reason",reason ? json_string(reason) : json_null(),
                "disks",0,"target","volume","candidates");
            if (mode==FORMAT_VOLUME || mode==RECREATE_VOLUME) {
                json_object_set_new(choice,"format_profiles",json_pack("[s,s]","quick","thorough"));
                json_object_set_new(choice,"check_media",json_boolean(media_check_available()));
            }
            json_array_append_new(operations,choice);
        }
        json_object_set_new(volume,"choices",operations);
    }
    return list;
}

static size_t raid_data_disks(size_t choice)
{
    const char *level=choices[choice].level;
    size_t count=choices[choice].disks;
    if (equals(level,"raid1"))
        return 1;
    if (equals(level,"raid10"))
        return count/2;
    if (equals(level,"raid5"))
        return count-1;
    if (equals(level,"raid6"))
        return count-2;
    return count;
}

static bool original_member(const struct inventory *inv,const struct disk *disk)
{
    return disk && (disk==inv->members[0] || disk==inv->members[1]);
}

static const char *managed_capability(const struct inventory *inv,enum mode mode,bool activate)
{
    if (access(MANAGED_HELPER,X_OK)<0)
        return "managed_tools_unavailable";
    if (inv->integrity_pending || replacement_pending("primary") || boot_owned("primary"))
        return "managed_recovery_required";
    if (mode==UNMOUNT_MANAGED || mode==ENABLE_BBL)
        return inv->managed==MANAGED_MOUNTED && inv->members[0] && inv->members[1] ? NULL : "managed_not_mounted";
    if (inv->managed!=MANAGED_UNMOUNTED)
        return "managed_unmount_required";
    if (!personality_available("raid1",activate))
        return "raid_personality_unavailable";
    if (mode==MOUNT_MANAGED)
        return NULL;
    if (!inv->members[0] || !inv->members[1])
        return "managed_member_identity_required";
    for (size_t i=0;i<2;i++)
        if (!supported_geometry(inv->members[i]) || !supported_partition(find_part(inv->members[i],3)))
            return "managed_member_geometry_unsupported";
    if (inv->members[0]->logical!=inv->members[1]->logical)
        return "incompatible_sector_sizes";
    if (access("/sbin/mke2fs",X_OK)<0 || access("/sbin/e2fsck",X_OK)<0)
        return "filesystem_tools_unavailable";
    if (access("/sbin/mdadm",X_OK)<0 && access("/usr/sbin/mdadm",X_OK)<0)
        return "raid_tools_unavailable";
    return NULL;
}

static json_t *managed_choice(const struct inventory *inv,size_t choice,bool thermal)
{
    enum mode mode=choices[choice].mode;
    const char *reason=managed_capability(inv,mode,false);
    if (!reason && managed_destructive(mode) && !thermal)
        reason="thermal_readiness_required";
    json_t *candidates=json_array();
    json_t *groups=json_array();
    if (!reason && mode==RECREATE_MANAGED) {
        json_array_append_new(groups,json_pack("[s,s]",inv->members[0]->id,inv->members[1]->id));
        for (size_t i=0;i<2;i++)
            json_array_append_new(candidates,json_string(inv->members[i]->id));
        const uint64_t sectors[]={512,4096};
        for (size_t i=0;i<sizeof(sectors)/sizeof(*sectors);i++) {
            json_auto_t *group=json_array();
            for (size_t j=0;j<inv->count;j++) {
                const struct disk *disk=&inv->disks[j];
                if (!original_member(inv,disk) && disk->logical==sectors[i] && structural_candidate(disk,PARTITION_ONLY))
                    json_array_append_new(group,json_string(disk->id));
            }
            if (json_array_size(group)>=2) {
                json_array_extend(candidates,group);
                json_array_append(groups,group);
            }
        }
    }
    json_t *option=json_pack("{s:s,s:i,s:b,s:o,s:s,s:o}","mode",choices[choice].name,
        "disks",(int)choices[choice].disks,"available",!reason,"reason",reason ? json_string(reason) : json_null(),
        "target","managed","candidates",candidates);
    if (managed_destructive(mode)) {
        json_object_set_new(option,"format_profiles",json_pack("[s,s]","quick","thorough"));
        json_object_set_new(option,"check_media",json_boolean(media_check_available()));
    }
    if (mode==RECREATE_MANAGED)
        json_object_set_new(option,"candidate_groups",groups);
    else
        json_decref(groups);
    return option;
}
#endif

static const char *capability(const struct inventory *inv,size_t choice,bool activate)
{
    if (choices[choice].mode==CREATE_ARRAY) {
#ifdef STORAGE_FDISK
        if (!inv->can_create_volume)
            return "managed_tools_unavailable";
#else
        (void)activate;
        return "partition_tools_unavailable";
#endif
    } else if (!inv->can_write)
        return inv->reason;
#ifdef STORAGE_FDISK
    if (choices[choice].mode==CREATE_PRIMARY_RAID1 && (!inv->volumes || json_array_size(inv->volumes) ||
        inv->data_views || replacement_pending("primary") || path_present(STATE "/storage-layout-resume") ||
        access(MANAGED_HELPER,X_OK)<0 || access("/usr/sbin/revival-raid-startup",X_OK)<0 ||
        access("/usr/sbin/revival-raid-read-write",X_OK)<0))
        return "primary_setup_unavailable";
#endif
    if (choices[choice].mode!=PARTITION_ONLY &&
        (access("/sbin/mke2fs",X_OK)<0 || access("/sbin/e2fsck",X_OK)<0))
        return "filesystem_tools_unavailable";
    if (choices[choice].level &&
        (access("/sbin/mdadm",X_OK)<0 && access("/usr/sbin/mdadm",X_OK)<0))
        return "raid_tools_unavailable";
#ifdef STORAGE_FDISK
    if (choices[choice].level && !personality_available(choices[choice].level,activate))
        return "raid_personality_unavailable";
#endif
    return NULL;
}

static json_t *choice_json(const struct inventory *inv,size_t choice,bool thermal)
{
    enum mode mode=choices[choice].mode;
    const char *why=capability(inv,choice,false);
    json_t *candidates=json_array();
    if (!why) {
        const struct disk *eligible[MAX_DISKS];
        size_t count=0;
        for (size_t i=0;i<inv->count;i++)
            if (structural_candidate(&inv->disks[i],mode))
                eligible[count++]=&inv->disks[i];
        for (size_t i=0;i<count;i++) {
            if (choices[choice].level) {
                size_t matching=0;
                for (size_t j=0;j<count;j++)
                    if (eligible[j]->logical==eligible[i]->logical)
                        matching++;
                if (matching<choices[choice].disks)
                    continue;
            }
            json_array_append_new(candidates,json_string(eligible[i]->id));
        }
        if (json_array_size(candidates)<choices[choice].disks)
            why=count<choices[choice].disks ? "insufficient_candidates" : "incompatible_sector_sizes";
        else if (choices[choice].level && !thermal)
            why="thermal_readiness_required";
        if (why)
            json_array_clear(candidates);
    }
    json_t *option=json_pack("{s:s,s:i,s:b,s:o,s:s,s:o}","mode",choices[choice].name,
        "disks",(int)choices[choice].disks,"available",!why,"reason",why ? json_string(why) : json_null(),
        "target",mode==FORMAT_PARTITION ? "partition" : "disk","candidates",candidates);
    if (mode==RAID1_PAIR || mode==CREATE_PRIMARY_RAID1)
        json_object_set_new(option,"raid",json_pack("{s:s,s:s,s:i,s:s}","level","raid1","metadata","1.0",
            "tolerated_failures",1,"matching","logical_sector_bytes"));
    if (mode==CREATE_ARRAY && why) {
        json_decref(option);
        return NULL;
    }
#ifdef STORAGE_FDISK
    if (mode==CREATE_ARRAY) {
        json_object_set_new(option,"raid",json_pack("{s:s,s:s,s:i,s:s}","level",choices[choice].level,
            "metadata","1.2","data_disks",(int)raid_data_disks(choice),"matching","logical_sector_bytes"));
        json_object_set_new(option,"format_profiles",json_pack("[s,s]","quick","thorough"));
        json_object_set_new(option,"check_media",json_boolean(media_check_available()));
    }
#endif
    return option;
}

static json_t *status_disk(const struct disk *disk,size_t limit,bool can_write,bool compact)
{
    json_t *description=disk_json(disk,limit);
    if (compact && strlen(disk->model)>20)
        json_object_set_new(description,"model",json_stringn(disk->model,20));
    if (can_write && structural_candidate(disk,PARTITION_ONLY))
        json_object_set_new(description,"layout_bytes",json_integer((json_int_t)partition_capacity(disk)));
    if (can_write && structural_candidate(disk,FORMAT_PARTITION)) {
        json_t *parts=json_array();
        size_t eligible=0;
        for (size_t i=0;i<disk->count;i++) {
            const struct partition *part=&disk->parts[i];
            if (supported_partition(part) && eligible++<limit)
                json_array_append_new(parts,json_pack("[i,I]",(int)part->number,(json_int_t)part->size));
        }
        json_object_set_new(description,"format_partitions",parts);
        if (eligible>limit)
            json_object_set_new(description,"format_partitions_truncated",json_true());
    }
    return description;
}

/* Read the pair together, then report each role separately. A spare, a
 * missing slot or an unresolved scan must never acquire a synthetic zero. */
static json_t *member_bbl(const struct bbl_result *bbl,bool have_slot,uint64_t slot)
{
    if (!have_slot || slot>1)
        return json_pack("{s:s,s:n,s:n,s:n}","status","unknown","sectors","pending","flags");
    const unsigned bit=1u<<slot;
    const bool unknown=(bbl->unknown & bit) || (bbl->status==BBL_UNKNOWN && !bbl->unknown);
    const char *status=(bbl->affected & bit) ? "risk" : unknown ? "unknown" : "clear";
    return json_pack("{s:s,s:o,s:o,s:i}","status",status,
        "sectors",unknown ? json_null() : json_integer((json_int_t)bbl->sectors[slot]),
        "pending",unknown ? json_null() : json_integer((json_int_t)bbl->pending[slot]),
        "flags",(int)bbl->flags[slot]);
}

static json_t *array_bbl(const struct bbl_result *bbl)
{
    char buffer[BBL_JSON_SIZE];
    return bbl_json(bbl,buffer,sizeof(buffer)) ? json_loads(buffer,0,NULL) : NULL;
}

static json_t *read_array_members(const char *path,bool *truncated,const struct bbl_result *bbl)
{
    json_t *members=json_array();
    DIR *root=opendir(path);
    if (!root || !members) {
        if (root)
            closedir(root);
        *truncated=true;
        return members;
    }
    struct dirent *entry;
    while ((entry=readdir(root))) {
        const char *name=entry->d_name;
        if (!begins(name,"dev-") || !name[4])
            continue;
        if (json_array_size(members)>=MAX_ARRAY_MEMBERS) {
            *truncated=true;
            break;
        }
        char component[PATH_MAX], device[64], state[96];
        uint64_t slot=0;
        if (snprintf(component,sizeof(component),"%s/%s",path,name)>=(int)sizeof(component) ||
            snprintf(device,sizeof(device),"/dev/%s",name+4)>=(int)sizeof(device)) {
            *truncated=true;
            continue;
        }
        bool have_state=scalar(component,"state",state,sizeof(state));
        bool have_slot=number(component,"slot",&slot);
        json_auto_t *row=json_pack("{s:s,s:s?,s:o}","device",device,
            "state",have_state ? state : NULL,"slot",have_slot ? json_integer((json_int_t)slot) : json_null());
        /* During replacement two dev-* entries can claim one role. Only
         * publish its counters on the actual rdN target. */
        struct stat dev,rd;
        bool mapped=bbl && have_slot && slot<2 &&
            !fstatat(dirfd(root),name,&dev,0) &&
            !fstatat(dirfd(root),slot ? "rd1" : "rd0",&rd,0) && bbl_same(&dev,&rd);
        if (!row || (bbl && json_object_set_new(row,"bbl",member_bbl(bbl,mapped,slot))<0) ||
            json_array_append(members,row)<0) {
            *truncated=true;
            break;
        }
    }
    closedir(root);
    return members;
}

/* Eligibility for a read-only preflight. The helper verifies the candidate member. */
#ifdef STORAGE_FDISK
static const char *rejoin_target(const struct inventory *inv,const struct md_array *array,const char *uuid)
{
    if (!uuid || !inv->complete || inv->arrays_truncated || array->mountpoints_truncated ||
        access(REJOIN_HELPER,X_OK)<0)
        return NULL;
    char path[64], level[32], state[32], sync[32];
    uint64_t missing;
    snprintf(path,sizeof(path),"/sys/block/%s",array->name);
    if (!scalar(path,"md/level",level,sizeof(level)) ||
        !(equals(level,"raid1") || equals(level,"raid5") || equals(level,"raid6") || equals(level,"raid10")) ||
        !scalar(path,"md/array_state",state,sizeof(state)) ||
        !(equals(state,"clean") || equals(state,"active") || equals(state,"active-idle")) ||
        !number(path,"md/degraded",&missing) || missing!=1 ||
        !scalar(path,"md/sync_action",sync,sizeof(sync)) || !equals(sync,"idle"))
        return NULL;
    if (equals(array->name,"md0"))
        return inv->managed==MANAGED_MOUNTED && !inv->integrity_pending && matching_uuid(uuid,inv->md_uuid) ?
            "primary" : NULL;
    const char *target=NULL;
    size_t index;
    json_t *record;
    json_array_foreach(inv->volumes,index,record) {
        const char *registered=field(record,"array_uuid");
        if (!registered || !uuid_text(registered,true) || !matching_uuid(uuid,registered))
            continue;
        if (target || !json_is_false(json_object_get(record,"pending")) || !equals(level,field(record,"level")))
            return NULL;
        target=field(record,"id");
        if (!target || !uuid_text(target,false))
            return NULL;
    }
    return target;
}
#endif

static json_t *array_status(const struct inventory *inv,const struct md_array *array)
{
    char path[64], md[72], device[40], state[32], level[32], sync[32], uuid[40], disks[48];
    snprintf(path,sizeof(path),"/sys/block/%s",array->name);
    snprintf(md,sizeof(md),"%s/md",path);
    snprintf(device,sizeof(device),"/dev/%s",array->name);
    if (!scalar(md,"array_state",state,sizeof(state)) || equals(state,"clear"))
        return NULL;
    bool have_level=scalar(md,"level",level,sizeof(level));
    bool have_sync=scalar(md,"sync_action",sync,sizeof(sync));
    bool native_id=native_array_uuid(path,uuid);
    const char *id=native_id ? uuid : NULL;
#ifdef STORAGE_FDISK
    /* If the kernel omits its UUID, only a verified owner can supply it. */
    if (!id && inv->managed==MANAGED_MOUNTED && equals(array->name,"md0") && managed_owner(inv,NULL))
        id=inv->md_uuid;
#else
    (void)inv;
#endif
    uint64_t count=0,degraded=0,sequence;
    bool have_count=scalar(md,"raid_disks",disks,sizeof(disks));
    if (have_count) {
        char *previous=strchr(disks,' ');
        if (previous)
            *previous='\0'; /* The configured target precedes the old value during a reshape. */
        have_count=uint_value(disks,&count);
    }
    bool have_degraded=number(md,"degraded",&degraded), members_truncated=false;
    bool pair=have_level && equals(level,"raid1") && have_count && count==2;
    struct bbl_result bbl;
    if (pair)
        bbl=bbl_scan(md);
    json_auto_t *members=read_array_members(md,&members_truncated,pair ? &bbl : NULL);
    dev_t current;
    if (!device_id(path,&current) || current!=array->device ||
        !number(path,"diskseq",&sequence) || sequence!=array->sequence || !members)
        return NULL;
    json_t *result=json_pack("{s:s?,s:s,s:s?,s:o,s:s,s:b,s:O,s:o,s:s?,s:O}",
        "uuid",id,"device",device,"level",have_level ? level : NULL,
        "member_count",have_count ? json_integer((json_int_t)count) : json_null(),
        "state",state,"mounted",array->mounted,"mountpoints",array->mountpoints,
        "degraded",have_degraded ? json_integer((json_int_t)degraded) : json_null(),
        "sync_action",have_sync ? sync : NULL,"members",members);
    if (pair && json_object_set_new(result,"bbl",array_bbl(&bbl))<0) {
        json_decref(result);
        return NULL;
    }
    if (members_truncated)
        json_object_set_new(result,"members_truncated",json_true());
    if (array->mountpoints_truncated)
        json_object_set_new(result,"mountpoints_truncated",json_true());
#ifdef STORAGE_FDISK
    const char *target=native_id ? rejoin_target(inv,array,id) : NULL;
    if (target) {
        json_object_set_new(result,"rejoin",json_true());
        json_object_set_new(result,"rejoin_volume",equals(target,"primary") ? json_null() : json_string(target));
    }
#endif
    return result;
}

static void attach_arrays(json_t *result,const struct inventory *inv)
{
    const size_t flags=JSON_COMPACT|JSON_ENSURE_ASCII;
    json_t *arrays=json_array();
    if (!arrays || json_object_set_new(result,"arrays",arrays)<0)
        return;
    json_object_set_new(result,"arrays_truncated",json_false());
    size_t size=json_dumpb(result,NULL,0,flags);
    if (!size || size>=LIMIT) {
        json_object_del(result,"arrays_truncated");
        json_object_del(result,"arrays");
        return;
    }
    bool truncated=inv->arrays_truncated;
    for (size_t i=0;i<inv->array_count;i++) {
        json_t *row=array_status(inv,&inv->arrays[i]);
        size_t bytes=json_dumpb(row,NULL,0,flags);
        if (!bytes || size+bytes+(json_array_size(arrays)>0)>=LIMIT) {
            json_decref(row);
            truncated=true;
            continue;
        }
        size+=(json_array_size(arrays)>0)+bytes;
        if (json_array_append_new(arrays,row)<0) {
            truncated=true;
            break;
        }
    }
    if (truncated)
        json_object_set_new(result,"arrays_truncated",json_true());
}

static void attach_array_progress(json_t *result,const struct inventory *inv,const struct boot_sync_sample *boot)
{
    const size_t flags=JSON_COMPACT|JSON_ENSURE_ASCII;
    json_t *arrays=json_object_get(result,"arrays"), *row;
    size_t index, size=0;
    json_array_foreach(arrays,index,row) {
        const char *device=field(row,"device"), *uuid=field(row,"uuid"), *action=field(row,"sync_action");
        if (!device || !begins(device,"/dev/") || !uuid || !(equals(action,"resync") || equals(action,"recover")))
            continue;
        for (size_t i=0;i<inv->array_count;i++) {
            const struct md_array *array=&inv->arrays[i];
            if (!equals(device+5,array->name))
                continue;
            struct sync_progress progress={0};
            if (equals(action,"resync") && equals(boot[i].uuid,uuid))
                progress=boot[i].progress;
            else {
                char path[64];
                snprintf(path,sizeof(path),"/sys/block/%s",array->name);
                if (!md_sync_progress(path,array,uuid,action,&progress))
                    break;
            }
            if (!size) {
                size=json_dumpb(result,NULL,0,flags);
                if (!size || size>=LIMIT)
                    return;
            }
            json_t *metrics=json_pack("{s:o,s:o}","percent",sync_percent(&progress),"eta_seconds",sync_eta(&progress));
            if (!metrics)
                break;
            size_t bytes=json_dumpb(metrics,NULL,0,flags)+sizeof(",\"sync_progress\":")-1;
            if (size+bytes>=LIMIT)
                json_decref(metrics);
            else if (json_object_set_new(row,"sync_progress",metrics)==0)
                size+=bytes;
            break;
        }
    }
}

#ifdef STORAGE_FDISK
/* Keep the synchronization wait and teardown independent of this gate. */
static bool pair_bbl_clear(const char *path,const char *level,uint64_t count)
{
    if (!equals(level,"raid1") || count!=2)
        return true;
    char md[PATH_MAX];
    int n=snprintf(md,sizeof(md),"%s/md",path);
    return n>0 && n<(int)sizeof(md) && bbl_scan(md).status==BBL_CLEAR;
}

struct recovery_entry {
    char uuid[37];
    const char *target,*name,*level;
    bool assemble,replace,pending,reconcile;
};

static void recovery_entry(const struct inventory *inv,struct recovery_entry *entry,
    const char *registered,const char *target,const char *name,const char *level,bool blocked)
{
    if (!(equals(level,"raid1") || equals(level,"raid5") || equals(level,"raid6") || equals(level,"raid10")) ||
        !canonical_raid_uuid(registered,entry->uuid))
        return;
    entry->target=target;
    entry->name=name;
    entry->level=level;
    entry->pending=replacement_pending(target);
    if (blocked || boot_owned(target))
        return;
    const struct md_array *found=NULL;
    char path[64], id[40];
    bool primary=equals(target,"primary");
    for (size_t i=0;i<inv->array_count;i++) {
        const struct md_array *array=&inv->arrays[i];
        snprintf(path,sizeof(path),"/sys/block/%s",array->name);
        if (!native_array_uuid(path,id) || !equals(id,entry->uuid))
            continue;
        if (found || primary!=equals(array->name,"md0") || array->mountpoints_truncated)
            return;
        found=array;
    }
    if (!found) {
        entry->reconcile=entry->pending && access(REPLACE_HELPER,X_OK)==0;
        entry->assemble=!entry->pending && access(ASSEMBLE_HELPER,X_OK)==0 &&
            (!primary || (!path_present(MD_SYS) && !inv->data_views));
        return;
    }
    snprintf(path,sizeof(path),"/sys/block/%s",found->name);
    char sync[32], state[32], actual[32];
    uint64_t missing;
    entry->reconcile=entry->pending && access(REPLACE_HELPER,X_OK)==0 &&
        number(path,"md/degraded",&missing) &&
        scalar(path,"md/sync_action",sync,sizeof(sync)) && equals(sync,"idle");
    if (entry->reconcile && missing==0 && equals(level,"raid1")) {
        uint64_t count;
        entry->reconcile=number(path,"md/raid_disks",&count) && count>=2 && count<=4 &&
            pair_bbl_clear(path,level,count);
    }
    entry->replace=!entry->pending && access(REPLACE_HELPER,X_OK)==0 &&
        number(path,"md/degraded",&missing) && missing==1 &&
        scalar(path,"md/level",actual,sizeof(actual)) && equals(actual,level) &&
        scalar(path,"md/sync_action",sync,sizeof(sync)) && equals(sync,"idle") &&
        scalar(path,"md/array_state",state,sizeof(state)) &&
        (equals(state,"active") || equals(state,"active-idle") || equals(state,"clean") ||
         (equals(state,"readonly") && !found->mounted));
}

static size_t read_recoveries(const struct inventory *inv,struct recovery_entry *entries,size_t limit)
{
    if (!inv->complete || inv->arrays_truncated || equals(inv->reason,"inventory_unverified"))
        return 0;
    size_t count=0,index;
    if (inv->managed!=MANAGED_NONE && count<limit) {
        recovery_entry(inv,&entries[count],inv->md_uuid,"primary","Volume dati principale","raid1",
            inv->integrity_pending || path_present(STATE "/" HOLD));
        if (entries[count].uuid[0]) count++;
    }
    json_t *record;
    json_array_foreach(inv->volumes,index,record) {
        if (count==limit) break;
        const char *target=field(record,"id"), *name=field(record,"name");
        if (!target || !uuid_text(target,false) || !name) continue;
        recovery_entry(inv,&entries[count],field(record,"array_uuid"),target,name,field(record,"level"),
            !json_is_false(json_object_get(record,"pending")));
        if (entries[count].uuid[0]) count++;
    }
    return count;
}

static json_t *replacement_candidates(const struct inventory *inv,const struct recovery_entry *entry)
{
    json_t *candidates=json_array();
    if (!entry->replace)
        return candidates;
    bool primary=equals(entry->target,"primary");
    /* Inventory suggests a target. Only preflight probes for signatures or ATA identity. */
    for (size_t i=0;i<inv->count;i++) {
        const struct disk *disk=&inv->disks[i];
        if (disk->protected || !supported_geometry(disk))
            continue;
        json_auto_t *parts=json_array();
        if (!disk->count)
            json_array_append_new(parts,json_pack("{s:i,s:I}","number",primary ? 3 : 1,
                "size_bytes",(json_int_t)partition_capacity(disk)));
        for (size_t j=0;j<disk->count && json_array_size(parts)<6;j++) {
            const struct partition *part=&disk->parts[j];
            if (supported_partition(part) && (!primary || part->number==3))
                json_array_append_new(parts,json_pack("{s:i,s:I}","number",(int)part->number,
                    "size_bytes",(json_int_t)part->size));
        }
        if (json_array_size(parts))
            json_array_append_new(candidates,json_pack("{s:s,s:b,s:O}","disk",disk->id,
                "blank",disk->count==0,"partitions",parts));
    }
    return candidates;
}

/* Read only the bounded status projection, never the private ownership
 * evidence. No SMART, member metadata or filesystem probes on dashboard polls. */
static void boot_status(json_t *list,const struct inventory *inv,struct boot_sync_sample *boot,const char *id,
    const char *name,const char *level,const char *registered)
{
    static const struct { const char *phase,*message; bool active; } reasons[]={
        {"waiting","RAID completo in sola lettura. Attendo le verifiche di sicurezza.",true},
        {"protections","Ripristino sospeso. Controlla temperatura, ventola e salute SMART dei dischi.",true},
        {"resync","Linux MD sta risincronizzando i membri. Il volume rimane smontato.",true},
        {"journal","Ripristino del solo journal ext4 in corso.",true},
        {"mounting","Verifica del volume prima di riattivare i servizi.",true},
        {"services","Volume disponibile. Attendo le protezioni o il riavvio dei servizi configurati.",true},
        {"complete","Ripristino completato. Il volume è stato rimontato.",false},
        {"readonly","Scrittura non autorizzata. Verifica la policy di avvio in scrittura prima di riavviare.",false},
        {"metadata","Verifica identità, ruoli, geometria e contatori dei membri. Non forzare l’assemblaggio.",false},
        {"topology","Stato del RAID cambiato. Controlla membri e attività MD prima di riprovare.",false},
        {"filesystem","Identità o stato ext4 non verificati. Controlla il volume offline.",false},
        {"journal_failed","Journal irrisolto. Richiedi una verifica offline del filesystem prima di riavviare.",false},
        {"mount_failed","Montaggio non confermato. Verifica il volume e le policy di avvio.",false},
        {"service_failed","Volume montato. Verifica i servizi configurati e riavvia quelli fermi.",false},
        {"missing","Membro assente o non identificato. Controlla i dischi e le opzioni di recupero degradato.",false},
    };
    if (!id || !name || !level || (!equals(id,"primary") && !uuid_text(id,false)))
        return;
    char path[80],phase[80];
    snprintf(path,sizeof(path),"revival-boot-%s.status",id);
    if (!scalar("/run",path,phase,sizeof(phase)))
        return;
    char *suffix=strchr(phase,' ');
    if (suffix)
        *suffix++='\0';
    if (equals(phase,"missing") && suffix && equals(suffix,"thermal"))
        strcpy(phase,"protections");
    for (size_t i=0;i<sizeof(reasons)/sizeof(*reasons);i++) {
        if (!equals(phase,reasons[i].phase))
            continue;
        const char *message=reasons[i].message;
        if (equals(phase,"missing") && equals(level,"raid0"))
            message="RAID0 richiede tutti i membri originali. Controlla i collegamenti o ripristina dal backup.";
        char uuid[37];
        bool have_uuid=canonical_raid_uuid(registered,uuid);
        bool md_confirmed=false;
        struct sync_progress progress={0};
        uint64_t sequence;
        if (have_uuid && equals(phase,"resync") && suffix && begins(suffix,"generation ") &&
            uint_value(suffix+sizeof("generation ")-1,&sequence) && sequence>0) {
            for (size_t j=0;j<inv->array_count;j++) {
                const struct md_array *array=&inv->arrays[j];
                if (array->sequence!=sequence || equals(id,"primary")!=equals(array->name,"md0"))
                    continue;
                char path[64];
                snprintf(path,sizeof(path),"/sys/block/%s",array->name);
                if (md_sync_progress(path,array,uuid,"resync",&progress)) {
                    md_confirmed=true;
                    boot[j].progress=progress;
                    strcpy(boot[j].uuid,uuid);
                }
                break;
            }
        }
        if (equals(phase,"resync") && !progress.total)
            message="Attendo l’avanzamento della risincronizzazione Linux MD.";
        json_t *row=json_pack("{s:s,s:s,s:s,s:b,s:s,s:o,s:o}","name",name,"phase",phase,
            "message",message,"active",reasons[i].active,"volume",id,
            "percent",sync_percent(&progress),"eta_seconds",sync_eta(&progress));
        if (have_uuid)
            json_object_set_new(row,"array_uuid",json_string(uuid));
        if (equals(phase,"resync"))
            json_object_set_new(row,"md_confirmed",json_boolean(md_confirmed));
        json_array_append_new(list,row);
        return;
    }
}

static void attach_boot_status(json_t *result,const struct inventory *inv,struct boot_sync_sample *boot)
{
    const size_t flags=JSON_COMPACT|JSON_ENSURE_ASCII;
    json_auto_t *list=json_array();
    boot_status(list,inv,boot,"primary","Volume dati principale","raid1",inv->md_uuid);
    size_t i;
    json_t *volume;
    json_array_foreach(inv->volumes,i,volume)
        boot_status(list,inv,boot,field(volume,"id"),field(volume,"name"),field(volume,"level"),
            field(volume,"array_uuid"));
    if (!json_array_size(list))
        return;
    json_object_set(result,"boot_recovery",list);
    /* Preserve stages and volume IDs when the disk inventory fills the response. */
    if (json_dumpb(result,NULL,0,flags)>=LIMIT) {
        json_t *row;
        json_array_foreach(list,i,row) {
            json_object_del(row,"array_uuid");
            json_object_del(row,"percent");
            json_object_del(row,"eta_seconds");
        }
    }
    while (json_array_size(list) && json_dumpb(result,NULL,0,flags)>=LIMIT) {
        i=json_array_size(list)-1;
        while (i && json_is_true(json_object_get(json_array_get(list,i),"active")))
            i--;
        if (json_is_true(json_object_get(json_array_get(list,i),"active")))
            i=json_array_size(list)-1;
        json_array_remove(list,i);
    }
    if (!json_array_size(list))
        json_object_del(result,"boot_recovery");
}

static void attach_recoveries(json_t *result,const struct inventory *inv)
{
    struct recovery_entry entries[MAX_ARRAYS]={0};
    size_t count=read_recoveries(inv,entries,MAX_ARRAYS);
    json_t *recoveries=json_array();
    if (!recoveries || json_object_set_new(result,"recoveries",recoveries)<0)
        return;
    const size_t flags=JSON_COMPACT|JSON_ENSURE_ASCII;
    size_t size=json_dumpb(result,NULL,0,flags);
    if (!size || size>=LIMIT) {
        json_object_del(result,"recoveries");
        return;
    }
    for (size_t i=0;i<count;i++) {
        const struct recovery_entry *entry=&entries[i];
        if (!entry->assemble && !entry->replace && !entry->pending)
            continue;
        json_t *row=json_pack("{s:s,s:s,s:s,s:o,s:b,s:b,s:b,s:b,s:o}","array_uuid",entry->uuid,
            "name",entry->name,"level",entry->level,"volume",
            equals(entry->target,"primary") ? json_null() : json_string(entry->target),
            "assemble",entry->assemble,"replace",entry->replace,"replacement_pending",entry->pending,
            "reconcile",entry->reconcile,
            "candidates",replacement_candidates(inv,entry));
        size_t bytes=json_dumpb(row,NULL,0,flags);
        if (!bytes || size+bytes+(json_array_size(recoveries)>0)>=LIMIT) {
            json_decref(row);
            continue;
        }
        size+=bytes+(json_array_size(recoveries)>0);
        if (json_array_append_new(recoveries,row)<0)
            break;
    }
}
#endif

#ifdef STORAGE_FDISK
static bool save_record(int dir,const char *name,json_t *data);

/* Reuse the inventory ID (boot, device, diskseq, size and sysfs path).
 * This volatile association is for display only, never for admission. */
static json_t *display_key(const struct disk *disk)
{
    char wwid[130], path[PATH_MAX], component[24], key[65];
    uint64_t sequence,port;
    json_auto_t *result=json_object();
    /* Host-relative libata port, independent of global ataN numbering. */
    snprintf(component,sizeof(component),"/%s/",disk->port);
    const char *ata=disk->port[0] ? strstr(disk->path,component) : NULL;
    if (ata && snprintf(path,sizeof(path),"%.*s/%s/ata_port/%s",
        (int)(ata-disk->path),disk->path,disk->port,disk->port)<(int)sizeof(path) &&
        number(path,"port_no",&port) && port>=1 && port<=4)
        json_object_set_new(result,"sata_port",json_integer((json_int_t)port));
    /* Hash exactly the WWID bytes accepted by storage-smart.sh. */
    if (scalar(disk->path,"device/wwid",wwid,sizeof(wwid)) && strlen(wwid)>=12 &&
        (begins(wwid,"naa.") || begins(wwid,"eui.") || begins(wwid,"t10.")) &&
        strspn(wwid,"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_. -")==strlen(wwid)) {
        digest(wwid,strlen(wwid),key);
        json_object_set_new(result,"smart_identity",json_string(key));
    }
    if (!number(disk->path,"diskseq",&sequence) || disk->sequence!=sequence)
        return NULL;
    return json_incref(result);
}

static void attach_display_keys(const struct inventory *inv,json_t *disks,int runtime)
{
    json_auto_t *previous=load_record(runtime,"display.json");
    json_auto_t *current=json_object();
    for (size_t i=0;i<inv->count;i++) {
        const struct disk *disk=&inv->disks[i];
        if (!disk->internal) continue;
        json_auto_t *item=json_incref(json_object_get(previous,disk->id));
        if (!item) item=display_key(disk);
        if (item) json_object_set(current,disk->id,item);
    }
    if (runtime>=0 && !json_equal(previous,current))
        save_record(runtime,"display.json",current);
    for (size_t i=0;i<inv->count;i++) {
        json_t *item=json_object_get(current,inv->disks[i].id);
        json_t *row=json_array_get(disks,i);
        json_int_t port=json_integer_value(json_object_get(item,"sata_port"));
        if (port>=1 && port<=4)
            json_object_set_new(row,"sata_port",json_integer(port));
        const char *key=field(item,"smart_identity");
        if (!lower_hex(key,64)) continue;
        size_t matches=0;
        for (size_t j=0;j<inv->count;j++)
            if (equals(key,field(json_object_get(current,inv->disks[j].id),"smart_identity"))) matches++;
        if (matches==1)
            json_object_set_new(row,"smart_identity",json_string(key));
    }
}
#endif

#ifdef STORAGE_FDISK
static void identify_capabilities(const struct inventory *inv,json_t *disks,json_t *result);
static void identify_response(json_t *body);
#endif

#ifdef STORAGE_FDISK
static int open_lock_at(int dir,const char *name);
#include "storage-bbl-plan.h"
#endif

static void status_response(const struct inventory *inv,json_t *job)
{
    /* Share any cold resync sample with the corresponding inventory generation. */
    struct boot_sync_sample boot[MAX_ARRAYS]={0};
    json_t *disks=json_array(), *modes=json_array();
    json_auto_t *candidate_sets=json_object();
    /* Keep candidate IDs and at least one selectable partition within the API limit. */
    bool compact=inv->count>8;
    size_t partitions_per_disk=compact ? 1 : (inv->count>6 ? 3 : 6);
    bool can_target=inv->can_write || inv->can_create_volume;
    bool thermal=true;
#ifdef STORAGE_FDISK
    can_target=can_target || (inv->managed==MANAGED_UNMOUNTED && inv->members[0] && inv->members[1] && !inv->integrity_pending);
#endif
    for (size_t i=0;i<inv->count;i++)
        json_array_append_new(disks,status_disk(&inv->disks[i],partitions_per_disk,can_target,compact));
#ifdef STORAGE_FDISK
    if (inv->physical_controller && (inv->can_create_volume || inv->can_write ||
        json_array_size(inv->volumes)>0 ||
        (inv->managed==MANAGED_UNMOUNTED && inv->members[0] && inv->members[1] && !inv->integrity_pending)))
        thermal=thermal_ready();
#endif
    for (size_t i=0;i<sizeof(choices)/sizeof(*choices);i++) {
        if (volume_mode(choices[i].mode) || choices[i].mode==ENABLE_BBL)
            continue;
        if (!managed_mode(choices[i].mode)) {
            json_t *option=choice_json(inv,i,thermal);
            if (option) {
                if (choices[i].mode==CREATE_ARRAY) {
                    /* With four free bays several RAID levels advertise the same disks. */
                    char count[16];
                    snprintf(count,sizeof(count),"%u",(unsigned)choices[i].disks);
                    json_object_set(candidate_sets,count,json_object_get(option,"candidates"));
                    json_object_set_new(option,"candidate_set",json_string(count));
                    json_object_del(option,"candidates");
                }
                json_array_append_new(modes,option);
            }
        }
#ifdef STORAGE_FDISK
        else if (inv->managed!=MANAGED_NONE)
            json_array_append_new(modes,managed_choice(inv,i,thermal));
#endif
    }
    char probe[32];
    const char *controller=inv->physical_controller ? "ready" :
        scalar("/run","revival-sata.state",probe,sizeof(probe)) && equals(probe,"initializing")
        ? "initializing" : "unavailable";
#ifdef STORAGE_QEMU_FIXTURE
    if (inv->count>1)
        controller="ready";
#endif
    json_t *result=json_pack("{s:i,s:s,s:s,s:o,s:o,s:o}","schema",1,"revision",inv->revision,
        "controller",controller,"disks",disks,"choices",modes,"job",job);
    if (json_object_size(candidate_sets))
        json_object_set(result,"candidate_sets",candidate_sets);
#ifdef STORAGE_FDISK
    if (json_array_size(inv->volumes)>0)
        json_object_set_new(result,"volumes",volume_status(inv,thermal));
    if (!inv->volumes)
        json_object_set_new(result,"volumes_unavailable",json_true());
    if (inv->managed!=MANAGED_NONE) {
        const char *status=inv->managed==MANAGED_MOUNTED ? "mounted" :
            inv->managed==MANAGED_UNMOUNTED ? "unmounted" : "unavailable";
        json_t *members=json_array();
        for (size_t i=0;i<2;i++)
            if (inv->members[i])
                json_array_append_new(members,json_string(inv->members[i]->id));
        const char *access="unknown";
        if (inv->managed==MANAGED_UNMOUNTED)
            access="unmounted";
        else if (inv->managed==MANAGED_MOUNTED && inv->managed_mount_rw==inv->managed_owner_rw)
            access=inv->managed_mount_rw ? "read-write" : "read-only";
        json_object_set_new(result,"managed",json_pack("{s:s,s:s,s:s,s:s,s:o,s:b}","state",status,
            "access",access,"array_uuid",inv->md_uuid,"filesystem_uuid",inv->fs_uuid,"members",members,
            "integrity_pending",inv->integrity_pending));
    }
    if (inv->managed!=MANAGED_NONE) bbl_attach(inv,json_object_get(result,"managed"));
    attach_boot_status(result,inv,boot);
#endif
    attach_arrays(result,inv);
#ifdef STORAGE_FDISK
    attach_recoveries(result,inv);
#endif
    attach_array_progress(result,inv,boot);
#ifdef STORAGE_FDISK
    if (!compact && inv->complete && inv->physical_controller) {
        int runtime=directory(RUNTIME,true);
        attach_display_keys(inv,disks,runtime);
        identify_capabilities(inv,disks,result);
        if (runtime>=0) close(runtime);
    }
#endif
    finish_response(OK,result,disks);
}

#ifdef STORAGE_FDISK
static void require_revision(json_t *body,const struct inventory *inv)
{
    if (!strict_string(body,"revision") || !lower_hex(field(body,"revision"),64))
        reject(INVALID,"Revisione obbligatoria.");
    if (!equals(field(body,"revision"),inv->revision))
        reject(CONFLICT,"Inventario cambiato. Aggiornare e preparare un nuovo piano.");
}

#endif

#ifdef STORAGE_FDISK
static const struct partition *find_part(const struct disk *disk,unsigned number)
{
    for (size_t i=0;i<disk->count;i++)
        if (disk->parts[i].number==number)
            return &disk->parts[i];
    return NULL;
}

static int open_block(const struct disk *disk,const struct partition *part,int flags)
{
    char name[32];
    snprintf(name,sizeof(name),"/dev/%s",part ? part->name : disk->name);
    int fd=open(name,flags|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK);
    if (fd<0)
        return -1;
    struct stat st;
    uint64_t seq,size;
    int logical;
    if (fstat(fd,&st)<0 || !S_ISBLK(st.st_mode) || st.st_rdev!=(part ? part->device : disk->device) ||
        ioctl(fd,BLKGETDISKSEQ,&seq)<0 || seq!=disk->sequence ||
        ioctl(fd,BLKGETSIZE64,&size)<0 || size!=(part ? part->size : disk->size) ||
        ioctl(fd,BLKSSZGET,&logical)<0 || (uint64_t)logical!=disk->logical) {
        close(fd);
        return -1;
    }
    return fd;
}

static int signatures(int fd,unsigned part,json_t *report,char *found_uuid,size_t length,bool *is_gpt)
{
    blkid_probe probe=blkid_new_probe();
    if (!probe)
        return -1;
    int count=0;
    if (blkid_probe_set_device(probe,fd,0,0)!=0 ||
        blkid_probe_enable_partitions(probe,part==0)!=0 ||
        blkid_probe_enable_superblocks(probe,1)!=0 ||
        blkid_probe_set_superblocks_flags(probe,BLKID_SUBLKS_DEFAULT|BLKID_SUBLKS_BADCSUM)!=0)
        count=-1;
    while (count>=0) {
        int rc=blkid_do_probe(probe);
        if (rc==1)
            break;
        if (rc!=0 || count>=16) {
            count=-1;
            break;
        }
        const char *type=NULL,*uuid=NULL,*kind="content";
        if (blkid_probe_lookup_value(probe,"PTTYPE",&type,NULL)==0) {
            kind="partition-table";
            if (is_gpt && equals(type,"gpt"))
                *is_gpt=true;
        } else
            blkid_probe_lookup_value(probe,"TYPE",&type,NULL);
        if (blkid_probe_lookup_value(probe,"UUID",&uuid,NULL)==0 &&
            found_uuid && equals(type,"ext4") && strlen(uuid)<length)
            strcpy(found_uuid,uuid);
        if (report && type) {
            json_t *number=part ? json_integer(part) : json_null();
            json_t *entry=json_pack("{s:o,s:s,s:s}","partition",number,"kind",kind,"type",type);
            if (uuid && strlen(uuid)<128 && strspn(uuid,"-:0123456789abcdefABCDEF")==strlen(uuid))
                json_object_set_new(entry,"uuid",json_string(uuid));
            json_array_append_new(report,entry);
        }
        count++;
    }
    blkid_free_probe(probe);
    return count;
}

static bool append_signatures(const struct disk *disk,const struct partition *part,json_t *report)
{
    int fd=open_block(disk,part,O_RDONLY);
    if (fd<0)
        return false;
    int result=signatures(fd,part ? part->number : 0,report,NULL,0,NULL);
    close(fd);
    return result>=0;
}

static bool inspect_response(const struct inventory *inv,json_t *body)
{
    require_revision(body,inv);
    const struct disk *disk=find_disk(inv,field(body,"disk"));
    if (json_object_size(body)!=2 || !strict_string(body,"disk") || !disk)
        reject(INVALID,"Disco non presente nell'inventario.");
    json_t *report=json_array();
    if (!append_signatures(disk,NULL,report))
        reject(UNAVAILABLE,"Lettura delle firme non disponibile.");
    for (size_t i=0;i<disk->count && i<SHOW_PARTS;i++)
        if (!append_signatures(disk,&disk->parts[i],report))
            reject(UNAVAILABLE,"Lettura delle firme della partizione non disponibile.");
    bool full = disk->parts_complete && disk->count<=SHOW_PARTS && json_array_size(report)<=24;
    while (json_array_size(report)>24)
        json_array_remove(report,json_array_size(report)-1);
    finish(OK,json_pack("{s:i,s:s,s:o,s:o,s:b}","schema",1,"revision",inv->revision,
        "disk",disk_json(disk,SHOW_PARTS),"signatures",report,"signatures_complete",full));
    return false;
}

static bool save_record(int dir,const char *name,json_t *data)
{
    char tmp[64];
    snprintf(tmp,sizeof(tmp),".tmp-%lu",(unsigned long)getpid());
    int fd=openat(dir,tmp,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);
    if (fd<0)
        return false;
    bool written=json_dumpfd(data,fd,JSON_COMPACT)==0 && fsync(fd)==0;
    if (close(fd)<0)
        written=false;
    if (written)
        written=renameat(dir,tmp,dir,name)==0 && fsync(dir)==0;
    if (!written)
        unlinkat(dir,tmp,0);
    return written;
}

static uint64_t uptime_seconds(void)
{
    struct timespec mark;
    if (clock_gettime(CLOCK_BOOTTIME,&mark)<0)
        reject(UNAVAILABLE,"Orologio monotono non disponibile.");
    return (uint64_t)mark.tv_sec;
}

static void hex_random(char *result,size_t bytes)
{
    unsigned char entropy[16];
    if (bytes>sizeof(entropy) || getrandom(entropy,bytes,GRND_NONBLOCK)!=(ssize_t)bytes)
        reject(UNAVAILABLE,"Generatore casuale non disponibile.");
    for (size_t i=0;i<bytes;i++)
        snprintf(result+i*2,3,"%02x",entropy[i]);
}

struct operation {
    enum mode mode;
    const char *name,*level,*volume_name,*volume_id,*mountpoint;
    const struct disk *disks[CREATE_MAX_MEMBERS];
    size_t count;
    unsigned part;
    uint64_t start,size;
    bool quick,check_media,replacement;
    const char *md_uuid,*fs_uuid;
    const struct disk *original[2];
    const char *recovery_target;
    char recovery_fingerprint[65], recovery_member[32], recovery_device[32];
    char bbl_token[65];
    bool bbl_rw;
    char primary_serials[2][65], primary_fingerprint[65];
    const char *primary_boot;
    uid_t primary_uid;
    gid_t primary_gid;
    unsigned recovery_slot, available_members, expected_members;
    bool recovery_thermal;
};

static bool new_members_clear(const struct operation *op)
{
    char paths[CREATE_MAX_MEMBERS][24];
    const char *check[3+CREATE_MAX_MEMBERS]={VOLUMES_HELPER,"check-new"};
    for (size_t i=0;i<op->count;i++) {
        snprintf(paths[i],sizeof(paths[i]),"/dev/%s",op->disks[i]->name);
        check[2+i]=paths[i];
    }
    return run(check,-1,35)==0;
}

static bool matching_signature(json_t *report,const char *type,const char *uuid)
{
    if (json_array_size(report)!=1)
        return false;
    json_t *entry=json_array_get(report,0);
    return equals(type,field(entry,"type")) && (!uuid || matching_uuid(field(entry,"uuid"),uuid));
}

static bool exact_signature(int fd,unsigned part,const char *type,const char *uuid)
{
    json_auto_t *report=json_array();
    return report && signatures(fd,part,report,NULL,0,NULL)==1 && matching_signature(report,type,uuid);
}

static bool verified_member_signature(int member,unsigned part,const struct operation *op)
{
    json_auto_t *report=json_array();
    int count=report ? signatures(member,part,report,NULL,0,NULL) : -1;
    if (count<1 || count>2 || (size_t)count!=json_array_size(report))
        return false;
    bool raid=false, ext4=false;
    for (size_t i=0;i<json_array_size(report);i++) {
        json_t *entry=json_array_get(report,i);
        const char *type=field(entry,"type"), *uuid=field(entry,"uuid");
        if (!raid && equals(type,"linux_raid_member") && matching_uuid(uuid,op->md_uuid))
            raid=true;
        else if (!ext4 && equals(type,"ext4") && matching_uuid(uuid,op->fs_uuid))
            ext4=true;
        else
            return false;
    }
    return raid;
}

static bool verified_array_member(const struct disk *disk,const struct partition *part,const struct operation *op)
{
    int whole=open_block(disk,NULL,O_RDONLY);
    if (whole<0)
        return false;
    json_auto_t *report=json_array();
    bool valid=report && signatures(whole,0,report,NULL,0,NULL)==1;
    close(whole);
    json_t *row=json_array_get(report,0);
    const char *table=field(row,"type");
    if (!valid || !equals(field(row,"kind"),"partition-table") || (!equals(table,"gpt") && !equals(table,"dos")))
        return false;
    int member=open_block(disk,part,O_RDONLY);
    if (member<0)
        return false;
    valid=verified_member_signature(member,part->number,op);
    close(member);
    return valid;
}

static bool target_clear(const struct disk *disk,const struct partition *part)
{
    int fd=open_block(disk,NULL,O_RDONLY);
    if (fd<0)
        return false;
    bool gpt=false;
    int signatures_on_disk=signatures(fd,0,NULL,NULL,0,&gpt);
    close(fd);
    if (!part)
        return disk->count==0 && signatures_on_disk==0;
    if (!gpt || signatures_on_disk!=1)
        return false;
    fd=open_block(disk,part,O_RDONLY);
    if (fd<0)
        return false;
    bool clear=signatures(fd,part->number,NULL,NULL,0,NULL)==0;
    close(fd);
    return clear;
}

static int blank_recovery_device(const char *node,bool whole)
{
    struct inventory inv={0};
    inventory_read(&inv,NULL);
    if (!inv.complete || equals(inv.reason,"inventory_unverified") || !swap_idle())
        return UNAVAILABLE;
    for (size_t i=0;i<inv.count;i++) {
        const struct disk *disk=&inv.disks[i];
        if (disk->protected || !supported_geometry(disk))
            continue;
        if (whole && equals(node,disk->name))
            return target_clear(disk,NULL) ? OK : UNAVAILABLE;
        for (size_t j=0;!whole && j<disk->count;j++) {
            const struct partition *part=&disk->parts[j];
            if (equals(node,part->name))
                return supported_partition(part) && target_clear(disk,part) ? OK : UNAVAILABLE;
        }
    }
    return UNAVAILABLE;
}

static void parse_format_profile(const struct inventory *inv,json_t *body,struct operation *op)
{
    const char *profile=field(body,"format_profile");
    json_t *check=json_object_get(body,"check_media");
    if (!strict_string(body,"format_profile") || (!equals(profile,"quick") && !equals(profile,"thorough")) ||
        (check && !json_is_boolean(check)))
        reject(INVALID,"Modalità di formattazione non valida.");
    op->quick=equals(profile,"quick");
    op->check_media=json_is_true(check);
    if (op->check_media && !media_check_available())
        reject(UNAVAILABLE,"Controllo dei blocchi non disponibile.");
    if (inv->physical_controller && !thermal_ready())
        reject(UNAVAILABLE,"thermal_readiness_required");
}

static void parse_managed(const struct inventory *inv,json_t *body,struct operation *op)
{
    bool destructive=managed_destructive(op->mode);
    const char *reason=managed_capability(inv,op->mode,true);
    if (reason)
        reject(UNAVAILABLE,reason);
    json_t *selected=json_object_get(body,"disks"), *check=json_object_get(body,"check_media");
    size_t count=op->mode==RECREATE_MANAGED ? 2 : 0;
    if (json_object_size(body)!=3U+(destructive ? (check ? 2U : 1U) : 0U) ||
        !json_is_array(selected) || json_array_size(selected)!=count)
        reject(INVALID,"Selezione del volume gestito non valida.");
    op->md_uuid=inv->md_uuid;
    op->fs_uuid=inv->fs_uuid;
    op->part=3;
    op->size=UINT64_MAX;
    if (destructive)
        parse_format_profile(inv,body,op);
    if (!inv->members[0] || !inv->members[1])
        return;
    op->count=2;
    for (size_t i=0;i<2;i++) {
        op->original[i]=inv->members[i];
        const struct disk *disk=op->original[i];
        if (count) {
            json_t *item=json_array_get(selected,i);
            const char *id=json_string_value(item);
            disk=id && json_string_length(item)==strlen(id) ? find_disk(inv,id) : NULL;
            if (!disk)
                reject(INVALID,"Identità del membro non valida.");
        }
        if (i && (op->disks[0]==disk || original_member(inv,op->disks[0])!=original_member(inv,disk) ||
            (destructive && op->disks[0]->logical!=disk->logical)))
            reject(INVALID,"Membri del RAID non validi.");
        const struct partition *part=NULL;
        if (original_member(inv,disk)) {
            part=find_part(disk,op->part);
            if (!part || (destructive && (!supported_geometry(disk) || !supported_partition(part) ||
                !verified_array_member(disk,part,op))))
                reject(CONFLICT,"Firma o geometria del membro incompatibile con il RAID gestito.");
        } else {
            if (!structural_candidate(disk,PARTITION_ONLY) || !target_clear(disk,NULL))
                reject(CONFLICT,"Firma o geometria incompatibile con un disco vuoto.");
            op->replacement=true;
            op->start=MIB;
        }
        op->disks[i]=disk;
        uint64_t size=part ? part->size : partition_capacity(disk);
        if (size<op->size)
            op->size=size;
    }
}

static void parse_volume(const struct inventory *inv,json_t *body,struct operation *op)
{
    bool destructive=op->mode==FORMAT_VOLUME || op->mode==RECREATE_VOLUME;
    json_t *selected=json_object_get(body,"disks");
    const char *id=field(body,"volume");
    if (!strict_string(body,"volume") || !uuid_text(id,false) || !json_is_array(selected) ||
        json_array_size(selected)!=0 ||
        json_object_size(body)!=4U+(destructive ? 1U+(json_object_get(body,"check_media")!=NULL) : 0U))
        reject(INVALID,"Selezione del volume non valida.");
    json_t *volume=NULL,*record;
    size_t index;
    json_array_foreach(inv->volumes,index,record) {
        if (equals(field(record,"id"),id)) {
            volume=record;
            break;
        }
    }
    if (!volume)
        reject(CONFLICT,"Il volume selezionato non è più disponibile.");
    const char *reason=volume_capability(inv,volume,op->mode,true,true);
    if (reason)
        reject(UNAVAILABLE,reason);
    op->volume_id=id;
    op->volume_name=field(volume,"name");
    op->level=field(volume,"level");
    op->md_uuid=field(volume,"array_uuid");
    op->fs_uuid=field(volume,"filesystem_uuid");
    op->mountpoint=field(volume,"mountpoint");
    if (!op->volume_name || !op->level || !op->mountpoint || !op->md_uuid || !op->fs_uuid ||
        !uuid_text(op->md_uuid,true) || !uuid_text(op->fs_uuid,false))
        reject(CONFLICT,"Identità del volume non verificabile.");
    if (destructive)
        parse_format_profile(inv,body,op);
}

static int capture_probe(const char *const command[],char *reply,size_t limit)
{
    int capture=memfd_create("revival-raid-probe",MFD_CLOEXEC);
    int result=capture>=0 ? run(command,capture,50) : -1;
    ssize_t size=result>=0 ? pread(capture,reply,limit,0) : -1;
    if (capture>=0)
        close(capture);
    if (size<=0 || (size_t)size>=limit || memchr(reply,'\0',(size_t)size))
        return -1;
    reply[size]='\0';
    return result;
}

static bool primary_serial(const struct disk *disk,char serial[65])
{
    int fd=open_block(disk,NULL,O_RDONLY);
    if (fd<0)
        return false;
    char device[24], text[4096];
    snprintf(device,sizeof(device),"/dev/%s",disk->name);
    const char *const command[]={"/bin/busybox","timeout","-k","1","4","smartctl","-i",device,NULL};
    bool okay=capture_probe(command,text,sizeof(text))==0;
    close(fd);
    fd=okay ? open_block(disk,NULL,O_RDONLY) : -1;
    if (fd<0)
        return false;
    close(fd);
    size_t matches=0;
    char *rest=NULL;
    for (char *line=strtok_r(text,"\n",&rest);line;line=strtok_r(NULL,"\n",&rest)) {
        static const char key[]="Serial Number:";
        if (strncasecmp(line,key,sizeof(key)-1))
            continue;
        const char *value=line+sizeof(key)-1;
        while (*value==' ' || *value=='\t')
            value++;
        size_t length=strlen(value);
        while (length && (value[length-1]==' ' || value[length-1]=='\t' || value[length-1]=='\r'))
            length--;
        if (++matches!=1 || !length || length>=65 || !isalnum((unsigned char)value[0]) ||
            strspn(value,"abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.-")!=length)
            return false;
        memcpy(serial,value,length);
        serial[length]='\0';
    }
    return matches==1;
}

#include "storage-bbl-check.h"

static bool primary_identities(struct operation *op)
{
    struct passwd owner,*entry;
    char buffer[2048];
    if (getpwnam_r("revival",&owner,buffer,sizeof(buffer),&entry) || !entry || !owner.pw_uid || !owner.pw_gid ||
        !primary_serial(op->disks[0],op->primary_serials[0]) ||
        !primary_serial(op->disks[1],op->primary_serials[1]) ||
        equals(op->primary_serials[0],op->primary_serials[1]))
        return false;
    op->primary_uid=owner.pw_uid;
    op->primary_gid=owner.pw_gid;
    char members[180];
    int length=snprintf(members,sizeof(members),"%s:%s:%ju:%ju",op->primary_serials[0],op->primary_serials[1],
        (uintmax_t)op->primary_uid,(uintmax_t)op->primary_gid);
    if (length<0 || (size_t)length>=sizeof(members))
        return false;
    digest(members,(size_t)length,op->primary_fingerprint);
    return true;
}

static void parse_rejoin(const struct inventory *inv,json_t *body,struct operation *op)
{
    const char *requested=field(body,"array_uuid");
    json_t *disks=json_object_get(body,"disks");
    if (json_object_size(body)!=4 || !strict_string(body,"array_uuid") ||
        !uuid_text(requested,false) || !json_is_array(disks) || json_array_size(disks))
        reject(INVALID,"Selezione del RAID per il reintegro non valida.");
    for (size_t i=0;i<inv->array_count;i++) {
        const struct md_array *array=&inv->arrays[i];
        char path[64], uuid[40];
        snprintf(path,sizeof(path),"/sys/block/%s",array->name);
        if (!native_array_uuid(path,uuid) || !equals(uuid,requested))
            continue;
        const char *target=rejoin_target(inv,array,uuid);
        if (!target || op->recovery_target)
            reject(CONFLICT,"Identità o stato del RAID cambiati.");
        op->recovery_target=target;
    }
    if (!op->recovery_target || (inv->physical_controller && !thermal_ready()))
        reject(UNAVAILABLE,"Il RAID non è pronto per il reintegro.");
    op->recovery_thermal=inv->physical_controller;
    op->md_uuid=requested;
    const char *const command[]={REJOIN_HELPER,"probe",requested,op->recovery_target,NULL};
    char reply[128], extra;
    if (capture_probe(command,reply,sizeof(reply))!=0)
        reject(UNAVAILABLE,"Membro originale non disponibile per il reintegro. Verifica dischi e stato del RAID.");
    if (sscanf(reply,"%64s %31s %u %c",op->recovery_fingerprint,op->recovery_member,&op->recovery_slot,&extra)!=3 ||
        !lower_hex(op->recovery_fingerprint,64) || !begins(op->recovery_member,"/dev/sd") ||
        op->recovery_slot>=CREATE_MAX_MEMBERS)
        reject(UNAVAILABLE,"Esito della verifica di reintegro non valido.");
}

static void replacement_refusal(const struct operation *op,const char *reply)
{
    char reason[16], required[21], actual[21], extra, message[200];
    uint64_t minimum, available;
    if (sscanf(reply,"%15s %20s %20s %c",reason,required,actual,&extra)!=3 ||
        !uint_value(required,&minimum) || !uint_value(actual,&available))
        return;
    if (equals(reason,"sector") && (minimum==512 || minimum==4096) && minimum!=available &&
        available==op->disks[0]->logical) {
        snprintf(message,sizeof(message),"Settori logici diversi. Il RAID richiede %s byte, il ricambio usa %s byte.",required,actual);
        finish(UNAVAILABLE,json_pack("{s:s,s:s,s:i,s:i}","error",message,"reason","logical_sector_mismatch",
            "required_logical_bytes",(int)minimum,"candidate_logical_bytes",(int)available));
    }
    if (equals(reason,"capacity") && available==op->size && minimum>available && minimum%512==0) {
        snprintf(message,sizeof(message),"Ricambio troppo piccolo. Servono almeno %s byte, ne sono disponibili %s.",required,actual);
        finish(UNAVAILABLE,json_pack("{s:s,s:s,s:I,s:I}","error",message,"reason","insufficient_capacity",
            "minimum_bytes",(json_int_t)minimum,"available_bytes",(json_int_t)available));
    }
}

static bool replacement_probe(const struct operation *op,char *fingerprint,unsigned *slot,bool explain)
{
    const char *const command[]={REPLACE_HELPER,op->mode==PREPARE_REPLACEMENT ? "probe-blank" : "probe",
        op->md_uuid,op->recovery_target,op->recovery_device,NULL};
    char reply[128], extra;
    int result=capture_probe(command,reply,sizeof(reply));
    if (explain && result==1)
        replacement_refusal(op,reply);
    return result==0 && sscanf(reply,"%64s %u %c",fingerprint,slot,&extra)==2 &&
        lower_hex(fingerprint,64) && *slot<CREATE_MAX_MEMBERS;
}

static bool intent_fingerprint(const char *target,char fingerprint[65])
{
    char path[128], data[4096];
    recovery_intent(path,target);
    int fd=open(path,O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);
    if (fd<0)
        return false;
    struct stat status;
    bool okay=owned_file(fd,S_IFREG,0600,sizeof(data)) && fstat(fd,&status)==0 && status.st_size>0 &&
        read(fd,data,sizeof(data))==status.st_size;
    close(fd);
    if (okay)
        digest(data,(size_t)status.st_size,fingerprint);
    return okay;
}

static void parse_recovery(const struct inventory *inv,json_t *body,struct operation *op)
{
    bool assemble=op->mode==ASSEMBLE_DEGRADED, prepare=op->mode==PREPARE_REPLACEMENT;
    bool reconcile=op->mode==RECONCILE_REPLACEMENT, without_disk=assemble || reconcile;
    const char *uuid=field(body,"array_uuid");
    json_t *disks=json_object_get(body,"disks");
    if (!strict_string(body,"array_uuid") || !uuid_text(uuid,false) ||
        json_object_size(body)!=(without_disk ? 4U : 5U) ||
        !json_is_array(disks) || json_array_size(disks)!=(without_disk ? 0U : 1U))
        reject(INVALID,"Selezione per il recupero RAID non valida.");
    struct recovery_entry rows[MAX_ARRAYS]={0};
    size_t count=read_recoveries(inv,rows,MAX_ARRAYS);
    const struct recovery_entry *entry=NULL;
    for (size_t i=0;i<count;i++) {
        if (!equals(rows[i].uuid,uuid)) continue;
        if (entry)
            reject(CONFLICT,"Identità del RAID ambigua.");
        entry=&rows[i];
    }
    if (!entry || !(assemble ? entry->assemble : reconcile ? entry->reconcile : entry->replace) ||
        (inv->physical_controller && !thermal_ready()))
        reject(UNAVAILABLE,"Il RAID non è pronto per questa operazione di recupero.");
    op->md_uuid=uuid;
    op->recovery_target=entry->target;
    op->level=entry->level;
    op->recovery_thermal=inv->physical_controller;
    if (reconcile) {
        if (!intent_fingerprint(entry->target,op->recovery_fingerprint))
            reject(CONFLICT,"Lo stato della sostituzione è cambiato.");
        return;
    }
    if (assemble) {
        const char *const command[]={ASSEMBLE_HELPER,"probe",uuid,entry->target,NULL};
        char reply[128], extra;
        if (capture_probe(command,reply,sizeof(reply))!=0 ||
            sscanf(reply,"%64s %u %u %c",op->recovery_fingerprint,&op->available_members,&op->expected_members,&extra)!=3 ||
            !lower_hex(op->recovery_fingerprint,64) || !op->available_members ||
            op->expected_members>CREATE_MAX_MEMBERS || op->available_members>=op->expected_members)
            reject(UNAVAILABLE,"I membri presenti non permettono un assemblaggio degradato verificabile.");
        return;
    }
    json_t *partition=json_object_get(body,"partition"), *id=json_array_get(disks,0);
    const char *value=json_string_value(id);
    const struct disk *disk=value && json_string_length(id)==strlen(value) ? find_disk(inv,value) : NULL;
    json_int_t part_number=json_integer_value(partition);
    bool primary=equals(entry->target,"primary");
    if (!disk || disk->protected || !supported_geometry(disk) || !json_is_integer(partition) ||
        part_number<1 || part_number>MAX_PARTS || (primary && part_number!=3) ||
        (prepare && (disk->count || part_number!=(primary ? 3 : 1))))
        reject(INVALID,"Disco o partizione di ricambio non selezionabile.");
    const struct partition *part=prepare ? NULL : find_part(disk,(unsigned)part_number);
    if ((!prepare && !supported_partition(part)) || !target_clear(disk,part))
        reject(CONFLICT,"Il ricambio deve essere libero e privo di firme riconoscibili.");
    op->count=1;
    op->disks[0]=disk;
    op->part=(unsigned)part_number;
    op->start=part ? part->start : MIB;
    op->size=part ? part->size : partition_capacity(disk);
    snprintf(op->recovery_device,sizeof(op->recovery_device),"/dev/%s",part ? part->name : disk->name);
    if (part)
        snprintf(op->recovery_member,sizeof(op->recovery_member),"/dev/%s",part->name);
    if (!replacement_probe(op,op->recovery_fingerprint,&op->recovery_slot,true))
        reject(UNAVAILABLE,"Ricambio o stato del RAID non verificabile. Rileggi lo stato e prepara un nuovo piano.");
}

static void parse_operation(const struct inventory *inv,json_t *body,struct operation *op)
{
    const char *name=field(body,"mode");
    enum mode recovery=recovery_operation(name);
    if (strict_string(body,"mode") && recovery_mode(recovery)) {
        op->mode=recovery;
        op->name=name;
        if (recovery==REJOIN_MEMBER)
            parse_rejoin(inv,body,op);
        else
            parse_recovery(inv,body,op);
        return;
    }
    size_t choice=choice_index(field(body,"mode"));
    if (!strict_string(body,"mode") || choice==sizeof(choices)/sizeof(*choices))
        reject(INVALID,"Operazione storage sconosciuta.");
    op->mode=choices[choice].mode;
    op->name=choices[choice].name;
    op->level=choices[choice].level;
    if (volume_mode(op->mode)) {
        parse_volume(inv,body,op);
        return;
    }
    if (managed_mode(op->mode)) {
        parse_managed(inv,body,op);
        return;
    }
    bool fresh_array=op->mode==CREATE_ARRAY;
    bool explicit_profile=json_object_get(body,"format_profile")!=NULL;
    bool check_media=json_object_get(body,"check_media")!=NULL;
    bool name_present=json_object_get(body,"name")!=NULL;
    size_t fields=fresh_array ? 3U+explicit_profile+check_media+name_present :
        3U+(json_object_get(body,"partition")!=NULL);
    if (json_object_size(body)!=fields || (fresh_array && check_media && !explicit_profile))
        reject(INVALID,"Campi del piano non validi.");
    const char *why=capability(inv,choice,true);
    if (why)
        reject(UNAVAILABLE,why);
    op->count=choices[choice].disks;
    if (fresh_array && explicit_profile)
        parse_format_profile(inv,body,op);
    else if (op->level && inv->physical_controller && !thermal_ready())
        reject(UNAVAILABLE,"thermal_readiness_required");
    if (fresh_array && !explicit_profile)
        op->quick=true;
    if (fresh_array && name_present) {
        op->volume_name=field(body,"name");
        const char *allowed="abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-";
        if (!strict_string(body,"name") || !*op->volume_name || strlen(op->volume_name)>24 ||
            strspn(op->volume_name,allowed)!=strlen(op->volume_name))
            reject(INVALID,"Nome del volume non valido.");
    }
    json_t *selected=json_object_get(body,"disks");
    if (!json_is_array(selected) || json_array_size(selected)!=op->count)
        reject(INVALID,"Selezione dei dischi non valida.");
    op->part=op->mode==RAID1_PAIR || op->mode==CREATE_PRIMARY_RAID1 ? 3 : 1;
    op->start=MIB;
    op->size=UINT64_MAX;
    json_t *number=json_object_get(body,"partition");
    if (op->mode==FORMAT_PARTITION) {
        if (!json_is_integer(number) || json_integer_value(number)<1 ||
            json_integer_value(number)>MAX_PARTS)
            reject(INVALID,"Numero di partizione non valido.");
        op->part=(unsigned)json_integer_value(number);
    } else if (number)
        reject(INVALID,"Numero di partizione non ammesso.");
    for (size_t i=0;i<op->count;i++) {
        json_t *id=json_array_get(selected,i);
        const char *value=json_string_value(id);
        const struct disk *disk=value && json_string_length(id)==strlen(value) ? find_disk(inv,value) : NULL;
        if (!disk || disk->protected)
            reject(INVALID,"Selezione protetta o non presente.");
        for (size_t j=0;j<i;j++)
            if (op->disks[j]==disk)
                reject(INVALID,"Disco selezionato più di una volta.");
        if (!supported_geometry(disk) ||
            (i>0 && disk->logical!=op->disks[0]->logical))
            reject(UNAVAILABLE,"Geometria disco non supportata.");
        const struct partition *part=op->mode==FORMAT_PARTITION ? find_part(disk,op->part) : NULL;
        if (op->mode==FORMAT_PARTITION && !supported_partition(part))
            reject(INVALID,"Partizione non disponibile o troppo piccola.");
        if (!target_clear(disk,part))
            reject(CONFLICT,"Firma, tabella o stato del supporto incompatibile con il piano.");
        op->disks[i]=disk;
        if (part)
            op->start=part->start;
        uint64_t size=part ? part->size : partition_capacity(disk);
        if (size<op->size)
            op->size=size;
    }
    if (fresh_array && !new_members_clear(op))
        reject(CONFLICT,"Identità hardware già registrata o non verificabile.");
    if (op->mode==CREATE_PRIMARY_RAID1) {
        if (!primary_identities(op))
            reject(CONFLICT,"Identità dei due dischi del primario non verificabile.");
        op->primary_boot=inv->boot;
    }
}

static int open_lock_at(int dir,const char *name)
{
    int fd=openat(dir,name,O_RDWR|O_CLOEXEC|O_NOFOLLOW|O_CREAT|O_NONBLOCK,0600);
    if (fd<0)
        return -1;
    if (!owned_file(fd,S_IFREG,0600,0) || flock(fd,LOCK_EX|LOCK_NB)<0) {
        close(fd);
        return -1;
    }
    return fd;
}

#include "storage-identify.h"

static void plan_response(const struct inventory *inv,json_t *body,int runtime)
{
    require_revision(body,inv);
    if (open_lock_at(runtime,"lock")<0)
        reject(CONFLICT,"Operazione storage in corso.");
    struct operation op={0};
    parse_operation(inv,body,&op);
    if (op.mode==ENABLE_BBL) bbl_plan(inv,&op,runtime,false);
    char id[33], confirmation[13];
    hex_random(id,16);
    hex_random(confirmation,6);
    json_t *layout=json_array();
    for (size_t i=0;i<op.count;i++) {
        uint64_t start=managed_mode(op.mode) && !op.replacement ? find_part(op.disks[i],op.part)->start : op.start;
        json_array_append_new(layout,json_pack("{s:s,s:i,s:I,s:I,s:s}",
            "disk",op.disks[i]->id,"partition",(int)op.part,"start_bytes",(json_int_t)start,
            "size_bytes",(json_int_t)op.size,"role",op.mode==CREATE_ARRAY || recovery_mode(op.mode) ? "raid-member" :
                op.mode==RAID1_PAIR || op.mode==CREATE_PRIMARY_RAID1 || managed_mode(op.mode) ? "raid1-member" : "data"));
    }
    bool creates_filesystem=op.mode!=PARTITION_ONLY && !recovery_mode(op.mode) && op.mode!=UNMOUNT_MANAGED && op.mode!=ENABLE_BBL && op.mode!=MOUNT_MANAGED &&
        op.mode!=UNMOUNT_VOLUME && op.mode!=MOUNT_VOLUME;
    json_t *public=json_pack("{s:i,s:s,s:s,s:i,s:s,s:o,s:s,s:o}","schema",1,
        "plan_id",id,"confirmation",confirmation,"expires_in",120,"mode",op.name,"layout",layout,
        "partition_table",op.mode==FORMAT_PARTITION || (recovery_mode(op.mode) && op.mode!=PREPARE_REPLACEMENT) || volume_mode(op.mode) ||
            (managed_mode(op.mode) && !op.replacement) ? "unchanged" : "gpt",
        "filesystem",creates_filesystem ? json_string("ext4") : json_null());
    if (op.mode==ENABLE_BBL) json_object_set_new(public,"bbl",json_string("legacy"));
    if (managed_mode(op.mode)) {
        json_object_set_new(public,"array_uuid",json_string(op.md_uuid));
        json_object_set_new(public,"filesystem_uuid",json_string(op.fs_uuid));
        if (managed_destructive(op.mode)) {
            json_object_set_new(public,"format_profile",json_string(op.quick ? "quick" : "thorough"));
            json_object_set_new(public,"check_media",json_boolean(op.check_media));
        }
        if (op.mode==RECREATE_MANAGED)
            json_object_set_new(public,"replacement_members",json_boolean(op.replacement));
    }
    if (op.mode==CREATE_ARRAY) {
        json_object_set_new(public,"raid_level",json_string(op.level));
        if (op.volume_name)
            json_object_set_new(public,"name",json_string(op.volume_name));
        size_t data_disks=raid_data_disks(choice_index(op.name));
        if (op.size<INT64_MAX/data_disks)
            json_object_set_new(public,"capacity_bytes",json_integer((json_int_t)(op.size*data_disks)));
        json_object_set_new(public,"format_profile",json_string(op.quick ? "quick" : "thorough"));
        json_object_set_new(public,"check_media",json_boolean(op.check_media));
    }
    if (op.mode==CREATE_PRIMARY_RAID1)
        json_object_set_new(public,"activation",json_string("mount-managed"));
    if (volume_mode(op.mode)) {
        json_object_set_new(public,"volume",json_string(op.volume_id));
        json_object_set_new(public,"name",json_string(op.volume_name));
        json_object_set_new(public,"mountpoint",json_string(op.mountpoint));
        json_object_set_new(public,"array_uuid",json_string(op.md_uuid));
        json_object_set_new(public,"filesystem_uuid",json_string(op.fs_uuid));
        if (creates_filesystem) {
            json_object_set_new(public,"format_profile",json_string(op.quick ? "quick" : "thorough"));
            json_object_set_new(public,"check_media",json_boolean(op.check_media));
        }
        if (op.mode==RECREATE_VOLUME) {
            size_t index;
            json_t *volume;
            json_array_foreach(inv->volumes,index,volume)
                if (equals(field(volume,"id"),op.volume_id)) {
                    json_object_set(public,"devices",json_object_get(volume,"devices"));
                    break;
                }
        }
    }
    if (recovery_mode(op.mode)) {
        json_object_set_new(public,"array_uuid",json_string(op.md_uuid));
        if (op.mode==ASSEMBLE_DEGRADED) {
            json_object_set_new(public,"available_members",json_integer(op.available_members));
            json_object_set_new(public,"expected_members",json_integer(op.expected_members));
        } else if (op.mode!=PREPARE_REPLACEMENT && op.mode!=RECONCILE_REPLACEMENT) {
            json_object_set_new(public,"member",json_string(op.recovery_member));
            json_object_set_new(public,"slot",json_integer(op.recovery_slot));
        }
        if (!equals(op.recovery_target,"primary"))
            json_object_set_new(public,"volume",json_string(op.recovery_target));
    }
    json_auto_t *record=json_pack("{s:O,s:O,s:I}", "request",body, "result",public,
        "deadline",(json_int_t)(uptime_seconds()+120));
    if (recovery_mode(op.mode))
        json_object_set_new(record,"recovery_fingerprint",json_string(op.recovery_fingerprint));
    if (op.mode==CREATE_PRIMARY_RAID1)
        json_object_set_new(record,"primary_fingerprint",json_string(op.primary_fingerprint));
    if (op.mode==ENABLE_BBL) json_object_set_new(record,"bbl_token",json_string(op.bbl_token));
    if (!save_record(runtime,PLAN,record))
        reject(UNAVAILABLE,"Piano temporaneo non salvato.");
    finish(OK,public);
}

static bool write_table(const struct disk *disk,int fd,const struct operation *op)
{
    if (signatures(fd,0,NULL,NULL,0,NULL)!=0)
        return false;
    struct fdisk_context *ctx=fdisk_new_context();
    struct fdisk_partition *part=fdisk_new_partition();
    struct fdisk_parttype *type=NULL;
    bool okay=false;
    if (!ctx || !part)
        goto out;
    fdisk_disable_dialogs(ctx,1);
    char name[24];
    snprintf(name,sizeof(name),"/dev/%s",disk->name);
    if (fdisk_assign_device_by_fd(ctx,fd,name,0)!=0 ||
        fdisk_get_sector_size(ctx)!=disk->logical || fdisk_create_disklabel(ctx,"gpt")!=0)
        goto out;
    const char *type_id=op->level ? "A19D880F-05FC-4D3B-A006-743F0F84911E" :
        "0FC63DAF-8483-4772-8E79-3D69D8477DE4";
    type=fdisk_label_parse_parttype(fdisk_get_label(ctx,"gpt"),type_id);
    size_t selected=SIZE_MAX;
    if (!type || fdisk_partition_set_type(part,type)!=0 ||
        fdisk_partition_set_start(part,op->start/disk->logical)!=0 ||
        fdisk_partition_set_size(part,op->size/disk->logical)!=0 ||
        fdisk_partition_size_explicit(part,1)!=0 ||
        fdisk_partition_set_partno(part,op->part-1)!=0 ||
        fdisk_add_partition(ctx,part,&selected)!=0 || selected!=op->part-1 ||
        fdisk_verify_disklabel(ctx)!=0 || fdisk_write_disklabel(ctx)!=0 ||
        fsync(fd)!=0 || ioctl(fd,BLKRRPART)<0)
        goto out;
    okay=true;
out:
    if (type)
        fdisk_unref_parttype(type);
    if (part)
        fdisk_unref_partition(part);
    if (ctx)
        fdisk_unref_context(ctx);
    return okay;
}

static bool partition_appeared(const struct disk *expected,const struct operation *op,struct disk *current)
{
    for (unsigned i=0;i<8;i++) {
        free(current->parts);
        memset(current,0,sizeof(*current));
        if (read_disk(expected->name,"",current) && current->sequence==expected->sequence &&
            current->device==expected->device && equals(current->path,expected->path) &&
            current->size==expected->size && current->logical==expected->logical &&
            current->internal && current->parts_complete) {
            const struct partition *part=find_part(current,op->part);
            if (part && part->start==op->start && part->size==op->size &&
                (op->mode==FORMAT_PARTITION || current->count==1))
                return true;
        }
        sleep(1);
    }
    return false;
}

static bool verify_table(const struct disk *disk,const struct operation *op)
{
    int fd=open_block(disk,NULL,O_RDONLY);
    if (fd<0)
        return false;
    bool gpt=false;
    int count=signatures(fd,0,NULL,NULL,0,&gpt);
    close(fd);
    return count==1 && gpt && find_part(disk,op->part);
}

static bool phase(int state,json_t *job,const char *name,const char *message)
{
    json_object_set_new(job,"phase",json_string(name));
    json_object_set_new(job,"message",json_string(message));
    return save_record(state,JOB,job);
}

static bool use_fd(char *path,size_t length,int fd)
{
    return fd>=0 && fcntl(fd,F_SETFD,0)==0 &&
        snprintf(path,length,"/proc/self/fd/%d",fd)<(int)length;
}

static bool ext4_prepare(int fd,json_t *job,const struct operation *op)
{
    char path[32], uuid[65]="";
    bool replace=managed_destructive(op->mode) && !op->replacement;
    if (!use_fd(path,sizeof(path),fd))
        return false;
    json_auto_t *current_signatures=replace ? json_array() : NULL;
    int current=signatures(fd,1,current_signatures,NULL,0,NULL);
    if (current!=0 ? (current!=1 || !replace || !matching_signature(current_signatures,"ext4",op->fs_uuid)) :
        op->mode==FORMAT_MANAGED)
        return false;
    const char *options=op->quick ? "nodiscard,lazy_itable_init=1,lazy_journal_init=1" :
        "nodiscard,lazy_itable_init=0,lazy_journal_init=0";
    char initial_options[128];
    if (op->mode==CREATE_PRIMARY_RAID1) {
        /* Dashboard file operations and ordinary managed shares use revival. */
        int length=snprintf(initial_options,sizeof(initial_options),"%s,root_owner=%ju:%ju,root_perms=0755",
            options,(uintmax_t)op->primary_uid,(uintmax_t)op->primary_gid);
        if (length<0 || (size_t)length>=sizeof(initial_options))
            return false;
        options=initial_options;
    }
    const char *mkfs[16]={"/sbin/mke2fs","-q","-t","ext4","-L","revival-data","-E",options};
    size_t index=8;
    if (replace)
        mkfs[index++]="-F";
    if (op->check_media)
        mkfs[index++]="-c";
    mkfs[index]=path;
    const char *const check[]={"/sbin/e2fsck","-f","-n",path,NULL};
    bool okay=run(mkfs,-1,op->check_media ? 48*60*60 : 7200)==0 && fsync(fd)==0 &&
        signatures(fd,1,NULL,uuid,sizeof(uuid),NULL)==1 && uuid[0] && run(check,-1,3600)==0;
    if (okay)
        json_object_set_new(job,"filesystem_uuid",json_string(uuid));
    return okay;
}

static const char *mdadm_path(void)
{
    if (access("/sbin/mdadm",X_OK)==0)
        return "/sbin/mdadm";
    return "/usr/sbin/mdadm";
}

static bool array_uuid(const char *device,const char *sysfs,const char *uuid)
{
    char native[40];
    if (native_array_uuid(sysfs,native))
        return matching_uuid(native,uuid);
    int capture=memfd_create("revival-mdadm",MFD_CLOEXEC);
    if (capture<0)
        return false;
    const char *const detail[]={mdadm_path(),"--detail","--export",device,NULL};
    char buffer[LIMIT];
    bool okay=false;
    if (run(detail,capture,8)==0 && lseek(capture,0,SEEK_SET)==0) {
        ssize_t size=read(capture,buffer,sizeof(buffer)-1);
        if (size>0) {
            buffer[size]='\0';
            char line[80];
            snprintf(line,sizeof(line),"\nMD_UUID=%s\n",uuid);
            okay=strstr(buffer,line)!=NULL;
        }
    }
    close(capture);
    return okay;
}

static bool array_members(const char *sysfs,const struct disk *members,size_t count,unsigned part)
{
    char path[PATH_MAX];
    if (snprintf(path,sizeof(path),"%s/slaves",sysfs)>=(int)sizeof(path))
        return false;
    DIR *folder=opendir(path);
    if (!folder)
        return false;
    struct dirent *entry;
    size_t matched=0;
    bool okay=true;
    while ((entry=readdir(folder))) {
        if (entry->d_name[0]=='.')
            continue;
        bool selected=false;
        for (size_t i=0;i<count;i++) {
            const struct partition *partition=find_part(&members[i],part);
            if (partition && equals(entry->d_name,partition->name))
                selected=true;
        }
        if (selected)
            matched++;
        else
            okay=false;
    }
    closedir(folder);
    return okay && matched==count;
}

static bool healthy_array(const char *device,const char *sysfs,const struct disk *members,
    const struct operation *op,const char *uuid)
{
    char action[32], level[32], metadata[32];
    uint64_t degraded;
    return array_members(sysfs,members,op->count,op->part) && array_uuid(device,sysfs,uuid) &&
        scalar(sysfs,"md/level",level,sizeof(level)) && equals(level,op->level) &&
        scalar(sysfs,"md/metadata_version",metadata,sizeof(metadata)) &&
        equals(metadata,op->mode==CREATE_ARRAY ? "1.2" : "1.0") &&
        (equals(level,"raid0") || (scalar(sysfs,"md/sync_action",action,sizeof(action)) &&
        equals(action,"idle") && number(sysfs,"md/degraded",&degraded) && degraded==0));
}

static bool select_array_device(const struct operation *op,char device[20],char sysfs[40])
{
    if (op->mode!=CREATE_ARRAY) {
        strcpy(device,"/dev/md0");
        strcpy(sysfs,MD_SYS);
        return op->mode==RECREATE_MANAGED ? primary_slot_free() : !foreign_md();
    }
    for (unsigned i=64;i<128;i++) {
        snprintf(device,20,"/dev/md%u",i);
        snprintf(sysfs,40,"/sys/class/block/md%u",i);
        if (access(sysfs,F_OK)<0 && errno==ENOENT) {
            struct stat status;
            if (lstat(device,&status)<0 ? errno==ENOENT :
                S_ISBLK(status.st_mode) && major(status.st_rdev)==9 && minor(status.st_rdev)==i)
                return true;
        }
    }
    return false;
}

static bool member_partuuid(const struct disk *disk,unsigned part,char uuid[37])
{
    int fd=open_block(disk,NULL,O_RDONLY);
    if (fd<0)
        return false;
    blkid_probe probe=blkid_new_probe();
    bool okay=false;
    if (probe && blkid_probe_set_device(probe,fd,0,0)==0) {
        blkid_partlist partitions=blkid_probe_get_partitions(probe);
        blkid_partition partition=partitions ? blkid_partlist_get_partition_by_partno(partitions,(int)part) : NULL;
        const char *identity=partition ? blkid_partition_get_uuid(partition) : NULL;
        if (identity && uuid_text(identity,false)) {
            memcpy(uuid,identity,37);
            okay=true;
        }
    }
    blkid_free_probe(probe);
    close(fd);
    return okay;
}

static bool register_array(const struct operation *op,const struct disk *members,const char *uuid,
    int state,json_t *job)
{
    char partuuids[CREATE_MAX_MEMBERS][37];
    const char *fs=field(job,"filesystem_uuid");
    if (!fs)
        return false;
    char fallback[16];
    snprintf(fallback,sizeof(fallback),"Volume-%.8s",uuid);
    const char *register_args[7+CREATE_MAX_MEMBERS]={VOLUMES_HELPER,"register",
        op->volume_name ? op->volume_name : fallback,op->level,uuid,fs};
    for (size_t i=0;i<op->count;i++) {
        if (!member_partuuid(&members[i],op->part,partuuids[i]))
            return false;
        register_args[6+i]=partuuids[i];
    }
    return phase(state,job,"adopting","Registrazione della nuova identità del volume.") &&
        run(register_args,-1,90)==0;
}

static bool primary_member_roles(const char *sysfs,const struct disk *members,unsigned number)
{
    for (size_t i=0;i<2;i++) {
        const struct partition *part=find_part(&members[i],number);
        char path[80];
        dev_t device;
        if (!part || snprintf(path,sizeof(path),"%s/md/rd%zu/block",sysfs,i)>=(int)sizeof(path) ||
            !device_id(path,&device) || device!=part->device)
            return false;
    }
    return true;
}

static bool primary_data_unmounted(void)
{
    FILE *mounts=fopen("/proc/self/mountinfo","re");
    if (!mounts)
        return false;
    bool clear=true;
    char *line=NULL;
    size_t capacity=0;
    while (getline(&line,&capacity,mounts)>=0) {
        char *rest=line;
        for (size_t i=0;i<4;i++)
            (void)strsep(&rest," ");
        const char *target=strsep(&rest," ");
        if (!target || equals(target,DATA_DIR) || begins(target,DATA_DIR "/")) {
            clear=false;
            break;
        }
    }
    clear=clear && !ferror(mounts);
    free(line);
    fclose(mounts);
    return clear;
}

static bool publish_new_policy(int state,const char *name,const char *value)
{
    char temp[64];
    snprintf(temp,sizeof(temp),".storage-primary-%lu",(unsigned long)getpid());
    int fd=openat(state,temp,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);
    if (fd<0)
        return false;
    size_t count=strlen(value);
    bool okay=write(fd,value,count)==(ssize_t)count && fsync(fd)==0;
    if (close(fd)<0)
        okay=false;
    /* No destination may have appeared since admission. Never overwrite policy. */
    if (okay)
        okay=linkat(state,temp,state,name,0)==0;
    return unlinkat(state,temp,0)==0 && fsync(state)==0 && okay;
}

static bool register_primary(const struct operation *op,const struct disk *members,const char *uuid,int state,json_t *job)
{
    const char *fs=field(job,"filesystem_uuid");
    if (!uuid_text(uuid,true) || !uuid_text(fs,false) || !op->primary_boot)
        return false;
    for (size_t i=0;i<2;i++) {
        char serial[65];
        if (!primary_serial(&members[i],serial) || !equals(serial,op->primary_serials[i]))
            return false;
    }
    if (!phase(state,job,"adopting","Registrazione del primo volume dati.") ||
        flock(state,LOCK_EX|LOCK_NB)<0)
        return false;
    char boot[38];
    bool okay=scalar("/proc/sys/kernel/random","boot_id",boot,sizeof(boot)) && equals(boot,op->primary_boot) &&
        p2_verified() && swap_idle() && !foreign_md() && primary_data_unmounted() &&
        !protected_policy() && !replacement_pending("primary") && !path_present(STATE "/storage-layout-resume");
    if (okay) {
        char policy[240], hold[208];
        snprintf(policy,sizeof(policy),"readwrite %s %s %s %s\n",uuid,fs,op->primary_serials[0],op->primary_serials[1]);
        snprintf(hold,sizeof(hold),"%s %s %s %s %ju %s %ju\nrw\n",uuid,fs,boot,
            members[0].name,(uintmax_t)members[0].sequence,members[1].name,(uintmax_t)members[1].sequence);
        /* S37 admits a primary only once raid-startup is published, and HOLD
         * keeps it offline until an explicit, independently verified mount. */
        okay=publish_new_policy(state,"raid-write",policy) &&
            publish_new_policy(state,"raid-write-autostart","enable\n") &&
            publish_new_policy(state,HOLD,hold);
        if (okay) {
            snprintf(policy,sizeof(policy),"readonly %s %s %s %s\n",uuid,fs,op->primary_serials[0],op->primary_serials[1]);
            okay=publish_new_policy(state,"raid-startup",policy);
        }
    }
    flock(state,LOCK_UN);
    return okay;
}

static bool array_prepare(const struct operation *op,struct disk *members,int *fds,int state,json_t *job)
{
    char random[33], uuid[36], option[48], paths[CREATE_MAX_MEMBERS][32];
    char device[20], sysfs[40], raid_level[24], raid_count[24];
    hex_random(random,16);
    snprintf(uuid,sizeof(uuid),"%.8s:%.8s:%.8s:%.8s",random,random+8,random+16,random+24);
    snprintf(option,sizeof(option),"--uuid=%s",uuid);
    snprintf(raid_level,sizeof(raid_level),"--level=%s",op->level);
    snprintf(raid_count,sizeof(raid_count),"--raid-devices=%u",(unsigned)op->count);
    if (!select_array_device(op,device,sysfs))
        return false;
    json_object_set_new(job,"array_uuid",json_string(uuid));
    if (!phase(state,job,"raid-creating","Creazione dell'array Linux MD."))
        return false;
    /* Member identity is carried by referenced block descriptors; MD needs its own claim. */
    bool new_volume=op->mode==CREATE_ARRAY;
    const char *create[10+CREATE_MAX_MEMBERS]={mdadm_path(),"--create",device,raid_level,
        new_volume ? "--metadata=1.2" : "--metadata=1.0",raid_count,"--run",option};
    size_t index=8;
    if (equals(op->level,"raid10"))
        create[index++]="--layout=n2";
    for (size_t i=0;i<op->count;i++) {
        if (!use_fd(paths[i],sizeof(paths[i]),fds[i]))
            return false;
        create[index++]=paths[i];
    }
    bool okay=run(create,-1,120)==0 &&
        phase(state,job,"synchronizing","Sincronizzazione iniziale dell'array.");
    /* Limit each wait so a loss of thermal readiness can stop our unmounted array. */
    bool monitor_thermal=controller_ready();
    const char *const wait_array[]={mdadm_path(),"--wait",device,NULL};
    uint64_t deadline=uptime_seconds()+48*60*60;
    while (okay && !healthy_array(device,sysfs,members,op,uuid)) {
        if (uptime_seconds()>=deadline || !array_members(sysfs,members,op->count,op->part) ||
            !array_uuid(device,sysfs,uuid) ||
            (monitor_thermal && !thermal_ready())) {
            okay=false;
            break;
        }
        if (run(wait_array,-1,30)!=0)
            sleep(1); /* --wait can return immediately when an array is already idle. */
    }
    okay=okay && (!monitor_thermal || thermal_ready()) &&
        phase(state,job,"formatting","Creazione ext4 sull'array sincronizzato.");
    int array=-1;
    if (okay) {
        /* mke2fs acquires the block-device exclusive claim itself. */
        array=open(device,O_RDWR|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);
        struct stat st;
        dev_t identity;
        okay=array>=0 && fstat(array,&st)==0 && S_ISBLK(st.st_mode) &&
            device_id(sysfs,&identity) && identity==st.st_rdev &&
            healthy_array(device,sysfs,members,op,uuid) && pair_bbl_clear(sysfs,op->level,op->count) &&
            ext4_prepare(array,job,op);
        if (array>=0)
            close(array);
    }
    if (okay && op->count==2 && equals(op->level,"raid1")) {
        struct operation created=*op;
        char status[16],token[65];
        created.md_uuid=uuid;
        created.disks[0]=&members[0];
        created.disks[1]=&members[1];
        const char *value=bbl_meta(&created,"plan","-",status,token) ? status : "unknown";
        json_object_set_new(job,"bbl",json_string(value));
    }
    if (okay && new_volume)
        okay=register_array(op,members,uuid,state,job);
    if (okay && op->mode==CREATE_PRIMARY_RAID1)
        okay=primary_member_roles(sysfs,members,op->part);
    if (array_members(sysfs,members,op->count,op->part) && array_uuid(device,sysfs,uuid)) {
        const char *const stop[]={mdadm_path(),"--stop",device,NULL};
        if (run(stop,-1,60)!=0)
            okay=false;
    } else {
        okay=false;
    }
    if (okay && op->mode==CREATE_PRIMARY_RAID1) {
        for (unsigned attempt=0;attempt<50 && path_present(sysfs);attempt++)
            usleep(50*1000);
        okay=!path_present(sysfs) && register_primary(op,members,uuid,state,job);
    }
    return okay;
}

static bool media_work(const struct operation *op,int state,json_t *job)
{
    struct disk current[CREATE_MAX_MEMBERS]={0};
    int whole[CREATE_MAX_MEMBERS], parts[CREATE_MAX_MEMBERS];
    for (size_t i=0;i<op->count;i++)
        whole[i]=parts[i]=-1;
    bool create_array=op->level!=NULL;
    if (create_array && !personality_available(op->level,true))
        return false;
    if (create_array && op->mode!=CREATE_ARRAY &&
        (op->mode==RECREATE_MANAGED ? !primary_slot_free() : foreign_md()))
        return false;
    bool okay=true;
    if (op->mode!=FORMAT_PARTITION) {
        /* Acquire and verify every whole disk before writing the first one. */
        for (size_t i=0;i<op->count;i++) {
            const struct disk *disk=op->disks[i];
            whole[i]=open_block(disk,NULL,O_RDWR|O_EXCL);
            if (whole[i]<0 || signatures(whole[i],0,NULL,NULL,0,NULL)!=0)
                okay=false;
        }
        if (okay && op->mode==CREATE_ARRAY)
            okay=new_members_clear(op);
        if (okay)
            okay=phase(state,job,"partitioning","Scrittura della tabella GPT selezionata.");
        for (size_t i=0;okay && i<op->count;i++)
            okay=write_table(op->disks[i],whole[i],op);
        for (size_t i=0;i<op->count;i++)
            if (whole[i]>=0)
                close(whole[i]);
    }
    for (size_t i=0;okay && i<op->count;i++)
        okay=partition_appeared(op->disks[i],op,&current[i]) && verify_table(&current[i],op);
    if (op->mode!=PARTITION_ONLY) {
        for (size_t i=0;okay && i<op->count;i++) {
            const struct partition *part=find_part(&current[i],op->part);
            /* Keep the verified descriptor pinned; mke2fs or MD takes its own claim. */
            parts[i]=open_block(&current[i],part,O_RDWR);
            okay=parts[i]>=0 && signatures(parts[i],op->part,NULL,NULL,0,NULL)==0;
        }
        if (okay && create_array)
            okay=array_prepare(op,current,parts,state,job);
        else if (okay)
            okay=phase(state,job,"formatting","Creazione e verifica ext4.") &&
                ext4_prepare(parts[0],job,op);
    }
    for (size_t i=0;i<op->count;i++) {
        if (parts[i]>=0)
            close(parts[i]);
        free(current[i].parts);
    }
    return okay;
}

static bool stop_expected_array(const struct disk members[2],const struct operation *op)
{
    const char *const stop[]={mdadm_path(),"--stop","/dev/md0",NULL};
    if (!array_members(MD_SYS,members,2,op->part) || !array_uuid("/dev/md0",MD_SYS,op->md_uuid) || run(stop,-1,60)!=0)
        return false;
    /* A stopped MD device can remain visible until the kernel drops its references. */
    for (unsigned attempt=0;attempt<50;attempt++) {
        if (!path_present(MD_SYS))
            return true;
        usleep(50*1000);
    }
    return false;
}

static int open_managed_device(const struct disk members[2],const struct operation *op,int flags)
{
    int fd=open("/dev/md0",flags|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK);
    struct stat status;
    dev_t device;
    uint64_t expected_seq, actual_seq;
    if (fd<0)
        return -1;
    if (fstat(fd,&status)<0 || !S_ISBLK(status.st_mode) || !device_id(MD_SYS,&device) || status.st_rdev!=device ||
        !number(MD_SYS,"diskseq",&expected_seq) || ioctl(fd,BLKGETDISKSEQ,&actual_seq)<0 || actual_seq!=expected_seq ||
        !healthy_array("/dev/md0",MD_SYS,members,op,op->md_uuid) ||
        !pair_bbl_clear(MD_SYS,"raid1",2)) {
        close(fd);
        return -1;
    }
    return fd;
}

static bool managed_member_paths(const struct operation *op,int fds[2],char paths[2][32])
{
    for (size_t i=0;i<2;i++) {
        const struct disk *disk=op->disks[i];
        const struct partition *part=find_part(disk,op->part);
        int exclusive=open_block(disk,part,O_RDONLY|O_EXCL);
        if (exclusive<0)
            return false;
        close(exclusive);
        fds[i]=open_block(disk,part,O_RDWR);
        if (!use_fd(paths[i],sizeof(paths[i]),fds[i]) || !verified_member_signature(fds[i],op->part,op))
            return false;
    }
    return true;
}

static bool complete_managed_change(const struct operation *op,int state,json_t *job)
{
    const char *md=field(job,"array_uuid"), *fs=field(job,"filesystem_uuid");
    if (!md || !fs || !uuid_text(md,true) || !uuid_text(fs,false) ||
        !phase(state,job,"adopting","Registrazione della nuova identità del volume."))
        return false;
    const char *const adopt[]={MANAGED_HELPER,"adopt",op->md_uuid,op->fs_uuid,md,fs,
        op->mode==RECREATE_MANAGED ? op->disks[0]->name : NULL,
        op->mode==RECREATE_MANAGED ? op->disks[1]->name : NULL,NULL};
    return run(adopt,-1,120)==0 && unlinkat(state,PENDING,0)==0 && fsync(state)==0;
}

static bool managed_destructive_work(const struct operation *op,int state,json_t *job)
{
    struct operation previous=*op;
    if (op->replacement) {
        previous.disks[0]=op->original[0];
        previous.disks[1]=op->original[1];
    }
    struct disk members[2]={*previous.disks[0],*previous.disks[1]};
    int fds[2]={-1,-1};
    char paths[2][32], option[48];
    snprintf(option,sizeof(option),"--uuid=%s",op->md_uuid);
    const char *const assemble[]={mdadm_path(),"--assemble","--readonly","--config=/dev/null",option,
        "/dev/md0",paths[0],paths[1],NULL};
    bool okay=phase(state,job,"validating","Verifica delle firme e dell’identità del RAID esistente.") &&
        managed_member_paths(&previous,fds,paths) && primary_slot_free() && run(assemble,-1,60)==0;
    int array=okay ? open_managed_device(members,op,O_RDONLY|O_EXCL) : -1;
    okay=array>=0 && exact_signature(array,1,"ext4",op->fs_uuid);
    if (array>=0)
        close(array);
    if (!okay) {
        stop_expected_array(members,op);
    } else {
        json_auto_t *pending=json_pack("{s:s,s:s,s:s}","array_uuid",op->md_uuid,"filesystem_uuid",op->fs_uuid,
            "mode",op->name);
        okay=pending && save_record(state,PENDING,pending);
        if (op->mode==FORMAT_MANAGED) {
            const char *const writable[]={mdadm_path(),"--readwrite","/dev/md0",NULL};
            okay=okay && phase(state,job,"formatting","Creazione e verifica ext4 sul volume RAID.") &&
                run(writable,-1,30)==0;
            array=okay ? open_managed_device(members,op,O_RDWR) : -1;
            okay=array>=0 && ext4_prepare(array,job,op);
            if (array>=0)
                close(array);
            okay=stop_expected_array(members,op) && okay;
            if (okay)
                json_object_set_new(job,"array_uuid",json_string(op->md_uuid));
        } else if (op->replacement) {
            okay=stop_expected_array(members,op) && okay;
            for (size_t i=0;i<2;i++) {
                close(fds[i]);
                fds[i]=-1;
            }
            okay=okay && media_work(op,state,job);
        } else {
            okay=stop_expected_array(members,op) && okay;
            okay=okay && phase(state,job,"resetting-raid","Rimozione dei metadati dei membri selezionati.");
            for (size_t i=0;okay && i<2;i++) {
                const char *const clear[]={mdadm_path(),"--zero-superblock",paths[i],NULL};
                okay=verified_member_signature(fds[i],op->part,op) &&
                    run(clear,-1,30)==0 && fsync(fds[i])==0;
            }
            okay=okay && array_prepare(op,members,fds,state,job);
        }
        okay=okay && complete_managed_change(op,state,job);
    }
    for (size_t i=0;i<2;i++)
        if (fds[i]>=0)
            close(fds[i]);
    return okay;
}

static bool managed_work(const struct operation *op,int state,json_t *job)
{
    if (managed_destructive(op->mode))
        return managed_destructive_work(op,state,job);
    bool mount=op->mode==MOUNT_MANAGED;
    const char *const command[]={MANAGED_HELPER,mount ? "mount" : "unmount",op->md_uuid,op->fs_uuid,NULL};
    return phase(state,job,mount ? "mounting" : "unmounting",mount ?
        "Ripristino del volume e dei servizi." : "Arresto dei servizi e smontaggio del volume.") &&
        run(command,-1,900)==0;
}

static bool volume_work(const struct operation *op,int state,json_t *job)
{
    switch (op->mode) {
        case MOUNT_VOLUME:
        case UNMOUNT_VOLUME: {
            bool mount=op->mode==MOUNT_VOLUME;
            const char *const command[]={VOLUMES_HELPER,mount ? "mount" : "unmount",op->volume_id,NULL};
            return phase(state,job,mount ? "mounting" : "unmounting",mount ?
                "Montaggio del volume selezionato." : "Smontaggio del volume selezionato.") &&
                run(command,-1,900)==0;
        }
        case FORMAT_VOLUME:
        case RECREATE_VOLUME: {
            bool format=op->mode==FORMAT_VOLUME;
            const char *const command[]={VOLUMES_HELPER,format ? "format" : "recreate",op->volume_id,
                op->fs_uuid,op->quick ? "quick" : "thorough",op->check_media ? "surface" : "none",NULL};
            int capture=memfd_create("revival-volume-result",MFD_CLOEXEC);
            if (capture<0)
                return false;
            bool done=phase(state,job,format ? "formatting" : "raid-creating",format ?
                "Creazione e verifica ext4 sul volume selezionato." : "Ricreazione dell'array selezionato.") &&
                (!controller_ready() || thermal_ready()) && run(command,capture,48*60*60)==0;
            char uuid[38]={0};
            if (done) {
                done=pread(capture,uuid,sizeof(uuid)-1,0)==37 && uuid[36]=='\n';
                uuid[36]='\0';
                done=done && uuid_text(uuid,false);
            }
            close(capture);
            if (done)
                json_object_set_new(job,"filesystem_uuid",json_string(uuid));
            return done;
        }
        default:
            return false;
    }
}

static bool prepare_replacement(const struct operation *op,int state,json_t *job)
{
    char fingerprint[65];
    unsigned slot;
    if (!replacement_probe(op,fingerprint,&slot,false) || !equals(fingerprint,op->recovery_fingerprint) ||
        slot!=op->recovery_slot || !phase(state,job,"partitioning","Preparazione della partizione di ricambio."))
        return false;
    const struct disk *disk=op->disks[0];
    int fd=open_block(disk,NULL,O_RDWR|O_EXCL);
    if (fd<0)
        return false;
    bool okay=write_table(disk,fd,op);
    close(fd);
    struct disk actual={0};
    okay=okay && partition_appeared(disk,op,&actual) && verify_table(&actual,op) &&
        target_clear(&actual,find_part(&actual,op->part));
    free(actual.parts);
    return okay;
}

static bool recovery_work(const struct operation *op,int state,json_t *job)
{
    if (op->recovery_thermal && (!controller_ready() || !thermal_ready()))
        return false;
    if (op->mode==PREPARE_REPLACEMENT)
        return prepare_replacement(op,state,job);
    if (op->mode==RECONCILE_REPLACEMENT) {
        char fingerprint[65];
        const char *const command[]={REPLACE_HELPER,"reconcile",op->recovery_target,NULL};
        return intent_fingerprint(op->recovery_target,fingerprint) && equals(fingerprint,op->recovery_fingerprint) &&
            phase(state,job,"reconciling","Verifica del membro ricostruito e registrazione del volume.") &&
            run(command,-1,105)==0;
    }
    bool rejoin=op->mode==REJOIN_MEMBER, assemble=op->mode==ASSEMBLE_DEGRADED;
    const char *const command[]={rejoin ? REJOIN_HELPER : assemble ? ASSEMBLE_HELPER : REPLACE_HELPER,
        "apply",op->md_uuid,op->recovery_target,
        rejoin || assemble ? op->recovery_fingerprint : op->recovery_device,
        rejoin || assemble ? NULL : op->recovery_fingerprint,NULL};
    return phase(state,job,assemble ? "assembling" : rejoin ? "rejoining" : "replacing",
        assemble ? "Assemblaggio del RAID in sola lettura." :
        rejoin ? "Verifica del membro e richiesta a Linux MD." : "Registrazione della sostituzione del membro.") &&
        run(command,-1,105)==0;
}

static const char *recovery_completed(enum mode mode)
{
    switch (mode) {
        case ASSEMBLE_DEGRADED: return "RAID assemblato in sola lettura. Il filesystem è smontato.";
        case PREPARE_REPLACEMENT: return "Partizione di ricambio pronta. Puoi preparare il piano di sostituzione.";
        case REPLACE_MEMBER: return "Ricambio affidato a Linux MD. Segui lo stato del RAID e la registrazione del membro.";
        case RECONCILE_REPLACEMENT: return "Stato della sostituzione verificato. Rileggi lo stato del RAID.";
        default: return "Richiesta di reintegro accettata. Segui la ricostruzione nello stato del RAID.";
    }
}

#include "storage-bbl-work.h"

static void commit_response(const struct inventory *inv,json_t *body,int runtime)
{
    bool backup=json_is_true(json_object_get(body,"backup"));
    if (json_object_size(body)!=(backup ? 3U : 2U) || !strict_string(body,"plan_id") ||
        !strict_string(body,"confirmation") || !lower_hex(field(body,"plan_id"),32) ||
        !lower_hex(field(body,"confirmation"),12))
        reject(INVALID,"Conferma del piano non valida.");
    /* The power operation uses its own lock and may take the RAID lock later. */
    int power=open_lock_at(AT_FDCWD,POWERLK);
    if (power<0)
        reject(CONFLICT,"Spegnimento o preparazione storage in corso.");
    if (open_lock_at(runtime,"lock")<0)
        reject(CONFLICT,"Altra operazione storage in corso.");
    json_auto_t *plan=load_record(runtime,PLAN);
    json_t *summary=json_object_get(plan,"result"), *request=json_object_get(plan,"request");
    json_int_t deadline=json_integer_value(json_object_get(plan,"deadline"));
    if (!json_is_object(request) || deadline<0 || (uint64_t)deadline<uptime_seconds() ||
        !equals(field(summary,"plan_id"),field(body,"plan_id")) ||
        !equals(field(summary,"confirmation"),field(body,"confirmation")))
        reject(CONFLICT,"Piano assente, scaduto o già utilizzato.");
    const char *name=field(request,"mode");
    enum mode recovery=recovery_operation(name);
    bool recovering=recovery_mode(recovery);
    size_t mode=choice_index(name);
    if (!recovering && mode>=sizeof(choices)/sizeof(*choices))
        reject(CONFLICT,"Operazione confermata non valida.");
    enum mode selected=recovering ? recovery : choices[mode].mode;
    if (backup!=(selected==ENABLE_BBL)) reject(INVALID,"Conferma del backup obbligatoria.");
    bool managed=managed_mode(selected), secondary=volume_mode(selected);
    if ((!managed || managed_destructive(selected)) && open_lock_at(AT_FDCWD,RAIDLK)<0)
        reject(CONFLICT,"Altra operazione storage in corso.");
    int state=open(STATE,O_RDONLY|O_NOFOLLOW|O_DIRECTORY|O_CLOEXEC);
    if (state<0 || flock(state,LOCK_EX|LOCK_NB)<0 || !p2_verified() || !swap_idle() ||
        (!recovering && !managed && !secondary && selected!=CREATE_ARRAY && (protected_policy() || foreign_md())))
        reject(CONFLICT,"Stato o topologia storage cambiati.");
    struct inventory checked={0};
    inventory_read(&checked,NULL);
    require_revision(request,&checked);
    struct operation op={0};
    parse_operation(&checked,request,&op);
    if (op.mode==ENABLE_BBL) {
        bbl_plan(&checked,&op,runtime,true);
        op.bbl_rw=checked.managed_mount_rw;
        if (!equals(field(plan,"bbl_token"),op.bbl_token))
            reject(CONFLICT,"Identità dei membri cambiata.");
    }
    if (recovering && !equals(field(plan,"recovery_fingerprint"),op.recovery_fingerprint))
        reject(CONFLICT,"Membro o stato del RAID cambiati. Rileggi lo stato e prepara un nuovo piano.");
    if (op.mode==CREATE_PRIMARY_RAID1 && !equals(field(plan,"primary_fingerprint"),op.primary_fingerprint))
        reject(CONFLICT,"Identità dei dischi cambiata. Rileggi l’inventario e prepara un nuovo piano.");
    if ((op.mode==MOUNT_MANAGED || op.mode==MOUNT_VOLUME) && flock(power,LOCK_SH|LOCK_NB)<0)
        reject(CONFLICT,"Spegnimento o preparazione storage in corso.");
    /* The member probes can outlast the remaining BBL confirmation window. */
    if (selected==ENABLE_BBL && uptime_seconds()>=(uint64_t)deadline)
        reject(CONFLICT,"Piano scaduto durante la verifica. Ripeti il controllo dei membri.");
    if (!equals(checked.boot,inv->boot) || unlinkat(runtime,PLAN,0)<0 || fsync(runtime)<0)
        reject(CONFLICT,"Piano non più utilizzabile.");
    int ready_pipe[2];
    if (pipe2(ready_pipe,O_CLOEXEC)<0)
        reject(UNAVAILABLE,"Impossibile avviare il job.");
    pid_t pid=fork();
    if (pid<0)
        reject(UNAVAILABLE,"Impossibile avviare il job.");
    if (!pid) {
        close(ready_pipe[0]);
        int fd=open("/dev/null",O_RDWR|O_CLOEXEC);
        if (fd<0 || setsid()<0 || dup2(fd,0)<0 || dup2(fd,1)<0 || dup2(fd,2)<0)
            _exit(1);
        json_auto_t *job=json_pack("{s:s,s:s,s:s,s:s,s:I,s:s}",
            "id",field(body,"plan_id"),"mode",op.name,"phase","queued",
            "message","Operazione confermata.","pid",(json_int_t)getpid(),"boot",checked.boot);
        if (job && recovering)
            json_object_set_new(job,"array_uuid",json_string(op.md_uuid));
        if (!job || !save_record(state,JOB,job) || write(ready_pipe[1],"Y",1)!=1)
            _exit(1);
        close(ready_pipe[1]);
        /* Release the p2 configuration lock before a possibly long resync. */
        flock(state,LOCK_UN);
        bool okay=op.mode==ENABLE_BBL ? bbl_work(&op,state,runtime,power,job) :
            recovering ? recovery_work(&op,state,job) : secondary ? volume_work(&op,state,job) :
            managed ? managed_work(&op,state,job) : media_work(&op,state,job);
        if (!okay && (op.mode==UNMOUNT_MANAGED || op.mode==UNMOUNT_VOLUME) &&
            flock(power,LOCK_SH|LOCK_NB)==0) {
            const char *const recover[]={secondary ? VOLUMES_HELPER : MANAGED_HELPER,"recover",
                secondary ? op.volume_id : op.md_uuid,secondary ? NULL : op.fs_uuid,NULL};
            run(recover,-1,120);
        }
        if (!okay)
            json_object_set(job,"failed_stage",json_object_get(job,"phase"));
        const char *completed=op.mode==ENABLE_BBL ? "Registro attivo su entrambi i membri. Volume e servizi ripristinati." :
            recovering ? recovery_completed(op.mode) :
            op.mode==UNMOUNT_MANAGED || op.mode==UNMOUNT_VOLUME ? "Volume smontato." :
            op.mode==MOUNT_MANAGED || op.mode==MOUNT_VOLUME ? "Volume montato." :
            op.mode==CREATE_PRIMARY_RAID1 ? "Volume dati registrato. Usa Monta volume per renderlo disponibile." :
            "Supporto preparato e verificato. Nessun montaggio o attivazione automatica.";
        if (okay && field(job,"bbl") && !equals(field(job,"bbl"),"ready"))
            completed="Creazione completata. Verifica la disponibilità del registro BBL in SMART.";
        const char *failed=op.mode==ENABLE_BBL ? "Verifica BBL incompleta. Controlla volume e servizi prima di riprendere." :
            recovering ? "Esito del recupero da verificare. Rileggi lo stato del RAID." :
            "Operazione incompleta. Verificare le firme e lo stato prima di intervenire.";
        phase(state,job,okay ? "prepared" : "partial",okay ? completed : failed);
        _exit(okay ? 0 : 1);
    }
    close(ready_pipe[1]);
    char ready=0;
    if (read(ready_pipe[0],&ready,1)!=1 || ready!='Y')
        reject(UNAVAILABLE,"Job non registrato. Aggiornare lo stato prima di riprovare.");
    finish(OK,json_pack("{s:i,s:o}","schema",1,"job",current_job(inv)));
}
#endif

int main(int argc,char **argv)
{
    umask(077);
    if (geteuid()!=0)
        reject(INVALID,"Operazione storage non valida.");
#ifdef STORAGE_FDISK
    if (argc==2 && equals(argv[1],"bbl-reconcile")) return bbl_reconcile();
    if (argc==3 && equals(argv[1],"ensure-personality"))
        return personality_available(argv[2],true) ? OK : UNAVAILABLE;
    if (argc==3 && begins(argv[2],"/dev/sd") &&
        (equals(argv[1],"blank-raid-member") || equals(argv[1],"blank-raid-device")))
        return blank_recovery_device(argv[2]+5,equals(argv[1],"blank-raid-device"));
    if (argc==4 && equals(argv[1],"partuuid") && begins(argv[2],"/dev/") && disk_name(argv[2]+5)) {
        struct disk disk={0};
        uint64_t part=0;
        char uuid[37];
        if (!uint_value(argv[3],&part) || part<1 || part>MAX_PARTS ||
            !read_disk(argv[2]+5,"",&disk) || !find_part(&disk,(unsigned)part) ||
            !member_partuuid(&disk,(unsigned)part,uuid))
            return UNAVAILABLE;
        puts(uuid);
        return OK;
    }
#endif
    if (argc!=2)
        reject(INVALID,"Operazione storage non valida.");
    struct inventory inv={0};
    bool status=equals(argv[1],"status");
    json_t *job=NULL;
    bool identify=equals(argv[1],"identify");
    if (status) inventory_read(&inv,&job);
    if (status)
        status_response(&inv,job);
    if (!identify && !equals(argv[1],"inspect") && !equals(argv[1],"plan") && !equals(argv[1],"commit"))
        reject(INVALID,"Operazione storage non valida.");
#ifdef STORAGE_FDISK
    char payload[LIMIT];
    size_t length=fread(payload,1,sizeof(payload),stdin);
    json_error_t error;
    json_auto_t *body=ferror(stdin) || !length || length>=sizeof(payload) ? NULL :
        json_loadb(payload,length,JSON_REJECT_DUPLICATES,&error);
    if (!json_is_object(body))
        reject(INVALID,"Richiesta storage non valida.");
    if (identify) {
        identify_response(body);
        return UNAVAILABLE;
    }
    if (equals(argv[1],"inspect") && json_object_get(body,"bbl_export"))
        bbl_export(body,directory(RUNTIME,true));
    inventory_read(&inv,NULL);
    if (equals(argv[1],"inspect")) {
        inspect_response(&inv,body);
    }
    int runtime=directory(RUNTIME,true);
    if (runtime<0)
        reject(UNAVAILABLE,"Stato temporaneo storage non disponibile.");
    if (equals(argv[1],"plan"))
        plan_response(&inv,body,runtime);
    commit_response(&inv,body,runtime);
#else
    reject(UNAVAILABLE,"Strumenti di ispezione e preparazione non disponibili.");
#endif
    return UNAVAILABLE;
}
