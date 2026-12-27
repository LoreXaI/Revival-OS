#ifndef REVIVAL_STORAGE_IDENTIFY_H
#define REVIVAL_STORAGE_IDENTIFY_H
/* Included by storage-layout.c. The green activity signal is an explicit,
 * bounded read of one verified member, never a GPIO or a RAID operation. */
#include "../storage-protection/admission.h"
#include <linux/hdreg.h>
#include <sys/resource.h>

#ifndef REVIVAL_IDENTIFY_PORT_MASK
#define REVIVAL_IDENTIFY_PORT_MASK 0
#endif
#if REVIVAL_IDENTIFY_PORT_MASK < 0 || REVIVAL_IDENTIFY_PORT_MASK > 3
#error Only controller ports 1 and 2 have an identification protocol
#endif

#define IDENTIFY_BOARD "qu43-v1.3-a125-uart0"
#define IDENTIFY_PCI "0000:01:00.0"
#define IDENTIFY_PROFILE "v1 " IDENTIFY_BOARD " " IDENTIFY_PCI " "
#define IDENTIFY_CONFIG "/etc/revival/storage-identify"

static unsigned identify_profile(void)
{
    char line[128];
    if (!REVIVAL_IDENTIFY_PORT_MASK ||
        !read_private_line(IDENTIFY_CONFIG,line,sizeof(line),false))
        return 0;
    unsigned allowed=equals(line,IDENTIFY_PROFILE "1,2") ? 3 :
        equals(line,IDENTIFY_PROFILE "1") ? 1 : equals(line,IDENTIFY_PROFILE "2") ? 2 : 0;
    allowed &= REVIVAL_IDENTIFY_PORT_MASK;
    if (!allowed || !scalar("/etc/revival","lcd-hardware",line,sizeof(line)) ||
        !equals(line,IDENTIFY_BOARD) || !has_marvell_controller("/sys/bus/pci/devices/" IDENTIFY_PCI))
        return 0;
    static const char compatible[]="qnap,ts419\0marvell,kirkwood";
    int fd=open("/sys/firmware/devicetree/base/compatible",O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
    if (fd<0) return 0;
    ssize_t n=read(fd,line,sizeof(line));
    close(fd);
    return n==(ssize_t)sizeof(compatible) && !memcmp(line,compatible,sizeof(compatible)) ? allowed : 0;
}

static bool identify_member(const struct inventory *inv,const struct disk *disk)
{
    char route[64];
    if (!disk || !inv->complete || !inv->physical_controller || inv->arrays_truncated ||
        !inv->state_verified || inv->managed!=MANAGED_MOUNTED || inv->integrity_pending ||
        inv->managed_mount_rw!=inv->managed_owner_rw || !inv->members[0] || !inv->members[1] ||
        (inv->members[0]!=disk && inv->members[1]!=disk) ||
        !disk->internal || !disk->parts_complete || !supported_geometry(disk))
        return false;
    snprintf(route,sizeof(route),"/" IDENTIFY_PCI "/%s/",disk->port);
    const struct partition *part=find_part(disk,3);
    return strstr(disk->path,route) && part && part->size>=64*MIB;
}

/* Reuse the already associated inventory. No power probe or member open on GET. */
static void identify_capabilities(const struct inventory *inv,json_t *disks,json_t *result)
{
    unsigned mask=identify_profile();
    if (!mask) return;
    json_auto_t *ports=json_array();
    for (unsigned port=1;port<=2;port++) {
        if (!(mask & (1u<<(port-1)))) continue;
        size_t matches=0;
        bool eligible=false;
        for (size_t i=0;i<inv->count;i++) {
            json_t *row=json_array_get(disks,i);
            if (json_integer_value(json_object_get(row,"sata_port"))!=port) continue;
            matches++;
            eligible=identify_member(inv,&inv->disks[i]) && lower_hex(field(row,"smart_identity"),64);
        }
        if (eligible && matches==1) json_array_append_new(ports,json_integer(port));
    }
    if (json_array_size(ports)) json_object_set(result,"identify_ports",ports);
}

static bool identify_matches(const char *dir,const char *name,const char *value)
{
    char text[64];
    return scalar(dir,name,text,sizeof(text)) && equals(text,value);
}

struct identify_request {
    const struct disk *disk;
    const struct partition *part;
    unsigned port,role;
    struct revival_ticket gate;
    uint64_t deadline;
};

static uint64_t identify_ms(void)
{
    struct timespec now;
    if (clock_gettime(CLOCK_BOOTTIME,&now)) reject(UNAVAILABLE,"identify_io_failed");
    return (uint64_t)now.tv_sec*1000+(uint64_t)now.tv_nsec/1000000;
}

/* A shared nonblocking test only. Never keep power, RAID, protection or
 * sampler locks across a drive request, especially a possible spin-up. */
static bool identify_idle(const char *path)
{
    int fd=open(path,O_RDONLY|O_NONBLOCK|O_NOFOLLOW|O_CLOEXEC);
    if (fd<0) return errno==ENOENT;
    bool ok=flock(fd,LOCK_SH|LOCK_NB)==0;
    close(fd);
    return ok;
}

static bool identify_thermal(void)
{
    char row[192],level[16],extra;
    uint64_t threshold;
    unsigned temp;
    unsigned long long stamp;
    if (path_present("/run/revival-thermal/stop") ||
        !number("/run/revival-thermal","threshold",&threshold) || threshold>125000 ||
        !scalar("/run/revival-thermal","state",row,sizeof(row))) return false;
    if (sscanf(row,"REVIVAL_THERMAL_CHECK observed full-write=submitted sensor=ok mC=%u uptime_s=%llu%c",
               &temp,&stamp,&extra)!=2 &&
        !(sscanf(row,"REVIVAL_THERMAL_CHECK observed fan-write=submitted sensor=ok mC=%u level=%15s uptime_s=%llu%c",
               &temp,level,&stamp,&extra)==3 &&
          (equals(level,"low") || equals(level,"medium") || equals(level,"high") || equals(level,"full"))))
        return false;
    uint64_t now=uptime_seconds();
    return temp<threshold && stamp<=now && now-stamp<=15;
}

static bool identify_ready(const struct identify_request *q)
{
    char state[32];
    dev_t dev;
    uint64_t seq;
    return identify_ms()<q->deadline && revival_revalidate(&q->gate) &&
        !path_present("/run/revival-supervision/shutdown") &&
        !path_present("/run/revival-supervision/maintenance") &&
        !path_present("/run/revival-storage-maintenance/active") &&
        /* The normal maintenance gate can coexist with a SMART warning.
         * The publisher removes active-alert when the episode clears. */
        !path_present("/run/revival-storage-events/active-alert") &&
        !path_present("/run/revival-storage-health/stopping") &&
        !path_present(STATE "/" PENDING) && !path_present(STATE "/" HOLD) &&
        !replacement_pending("primary") && identify_idle(POWERLK) && identify_idle(RAIDLK) &&
        identify_thermal() && identify_matches(MD_SYS,"md/level","raid1") &&
        identify_matches(MD_SYS,"md/raid_disks","2") && identify_matches(MD_SYS,"md/degraded","0") &&
        identify_matches(MD_SYS,"md/sync_action","idle") &&
        scalar(MD_SYS,"md/array_state",state,sizeof(state)) &&
        (equals(state,"clean") || equals(state,"active-idle") || equals(state,"active")) &&
        identify_matches(MD_SYS,"md/rd0/state","in_sync") && identify_matches(MD_SYS,"md/rd1/state","in_sync") &&
        device_id(q->role ? MD_SYS "/md/rd1/block" : MD_SYS "/md/rd0/block",&dev) &&
        dev==q->part->device && number(q->disk->path,"diskseq",&seq) && seq==q->disk->sequence &&
        identify_matches(q->disk->path,"device/state","running") &&
        identify_matches(q->disk->path,"device/power/runtime_status","active");
}

/* HDIO_DRIVE_CMD uses libata's ATA PASS-THROUGH(16). Require returned
 * taskfile registers, no BSY/DF/DRQ/ERR and no ambiguous vendor mode. */
enum identify_power { POWER_UNKNOWN, POWER_SPINNING, POWER_STANDBY };
static enum identify_power identify_power(int fd)
{
    unsigned char args[4]={WIN_CHECKPOWERMODE1,0,0,0};
    if (ioctl(fd,HDIO_DRIVE_CMD,args)!=0 || (args[0]&0xe9)!=0x40 || args[1])
        return POWER_UNKNOWN;
    switch (args[2]) {
    case 0xff: case 0x80: return POWER_SPINNING;
    case 0: case 1: return POWER_STANDBY;
    default: return POWER_UNKNOWN;
    }
}

/* A cached observation can request confirmation. It can never grant I/O. */
static bool identify_sleeping(unsigned role,const struct disk *disk,const char *wwid)
{
    char row[512],identity[65];
    unsigned long long sequence,stamp;
    return read_private_line(role ? "/run/revival-storage-health/power-1" :
        "/run/revival-storage-health/power-0",row,sizeof(row),false) &&
        sscanf(row,"%llu %*s standby %*s w%64[0-9a-f] %llu",&sequence,identity,&stamp)==3 &&
        sequence==disk->sequence && equals(identity,wwid) &&
        stamp<=uptime_seconds() && uptime_seconds()-stamp<15;
}

static void identify_read(const struct identify_request *q,int fd,off_t offset,uint64_t last_start)
{
    unsigned char page[4096] __attribute__((aligned(4096)));
    uint64_t seq;
    if (!identify_ready(q)) reject(CONFLICT,"identify_interlock");
    if (ioctl(fd,BLKGETDISKSEQ,&seq) || seq!=q->disk->sequence)
        reject(CONFLICT,"identify_changed");
    /* Include admission time in the same start window as the lab pulse. */
    if (identify_ms()>last_start) reject(UNAVAILABLE,"identify_io_failed");
    ssize_t n=pread(fd,page,sizeof(page),offset);
    explicit_bzero(page,sizeof(page));
    if (n!=sizeof(page) || identify_ms()>=q->deadline) reject(UNAVAILABLE,"identify_io_failed");
}

static void identify_signal(const struct identify_request *q,int fd)
{
    uint64_t start=identify_ms();
    for (unsigned i=0;i<8;i++) {
        uint64_t due=start+100*i;
        struct timespec when={due/1000,(long)(due%1000)*1000000L};
        if (clock_nanosleep(CLOCK_BOOTTIME,TIMER_ABSTIME,&when,NULL))
            reject(UNAVAILABLE,"identify_io_failed");
        identify_read(q,fd,(8+i)*MIB,due+20);
        if (identify_ms()>due+50) reject(UNAVAILABLE,"identify_io_failed");
    }
}

static void identify_response(json_t *body)
{
    if (json_object_size(body)!=3 || !strict_string(body,"disk") || !lower_hex(field(body,"disk"),64) ||
        !strict_string(body,"revision") || !lower_hex(field(body,"revision"),64) ||
        !json_is_boolean(json_object_get(body,"wake")))
        reject(INVALID,"identify_invalid");
    unsigned mask=identify_profile();
    if (!mask) reject(UNAVAILABLE,"identify_unsupported");
    int runtime=directory(RUNTIME,true);
    if (runtime<0 || open_lock_at(runtime,"lock")<0) reject(CONFLICT,"identify_busy");
    struct inventory inv={0};
    inventory_read(&inv,NULL);
    const struct disk *disk=find_disk(&inv,field(body,"disk"));
    if (!equals(field(body,"revision"),inv.revision) || !disk) reject(CONFLICT,"identify_changed");
    if (!identify_member(&inv,disk)) reject(UNAVAILABLE,"identify_unsupported");
    json_auto_t *key=display_key(disk);
    const char *identity=field(key,"smart_identity");
    json_int_t port=json_integer_value(json_object_get(key,"sata_port"));
    if (!lower_hex(identity,64) || port<1 || port>2 || !(mask & (1u<<(port-1))))
        reject(UNAVAILABLE,"identify_unsupported");
    for (size_t i=0;i<inv.count;i++) {
        const struct disk *other=&inv.disks[i];
        if (other==disk || !other->internal) continue;
        json_auto_t *item=display_key(other);
        if (!item || equals(identity,field(item,"smart_identity")) ||
            json_integer_value(json_object_get(item,"sata_port"))==port)
            reject(CONFLICT,"identify_changed");
    }
    struct identify_request q={.disk=disk,.part=find_part(disk,3),.port=(unsigned)port};
    dev_t d0,d1;
    if (!device_id(MD_SYS "/md/rd0/block",&d0) || !device_id(MD_SYS "/md/rd1/block",&d1) ||
        d0==d1 || (d0!=q.part->device && d1!=q.part->device))
        reject(CONFLICT,"identify_changed");
    q.role=d1==q.part->device;
    bool wake=json_is_true(json_object_get(body,"wake"));
    if (!wake && identify_sleeping(q.role,disk,identity)) reject(CONFLICT,"wake_confirmation_required");

    struct rlimit zero={0,0};
    int maintenance;
    if (setrlimit(RLIMIT_CORE,&zero) || !revival_permit(&q.gate) ||
        sscanf(q.gate.proof,"v1 %*s %*s %*s %*s %*s %d",&maintenance)!=1 || maintenance)
        reject(CONFLICT,"identify_interlock");
    q.deadline=identify_ms()+(wake ? 20000 : 3000);
    if (!identify_ready(&q)) reject(CONFLICT,"identify_interlock");
    json_auto_t *last=load_record(runtime,"identify.json");
    if (path_present(RUNTIME "/identify.json") && (!last || !json_is_integer(json_object_get(last,"until")) ||
        json_integer_value(json_object_get(last,"until"))>(json_int_t)uptime_seconds()))
        reject(CONFLICT,"identify_cooldown");
    int whole=open_block(disk,NULL,O_RDONLY);
    if (whole<0) reject(CONFLICT,"identify_changed");
    enum identify_power power=identify_power(whole);
    if (power==POWER_UNKNOWN) reject(UNAVAILABLE,"identify_power_unknown");
    if (power==POWER_STANDBY && !wake) reject(CONFLICT,"wake_confirmation_required");
    int fd=open_block(disk,q.part,O_RDONLY|O_DIRECT);
    if (fd<0) reject(CONFLICT,"identify_changed");
    json_auto_t *rate=json_pack("{s:I}","until",(json_int_t)uptime_seconds()+15);
    if (!rate || !save_record(runtime,"identify.json",rate)) reject(CONFLICT,"identify_interlock");
    if (power==POWER_STANDBY) {
        identify_read(&q,fd,7*MIB,q.deadline-1);
        if (!identify_ready(&q)) reject(CONFLICT,"identify_interlock");
        if (identify_power(whole)!=POWER_SPINNING) reject(UNAVAILABLE,"identify_power_unknown");
    }
    identify_signal(&q,fd);
    if (!identify_ready(&q)) reject(CONFLICT,"identify_interlock");
    if (close(fd) || close(whole)) reject(UNAVAILABLE,"identify_io_failed");
    finish(OK,json_pack("{s:i,s:s,s:i,s:s}","schema",1,"disk",disk->id,"port",(int)q.port,
        "revision",inv.revision));
}
#endif
