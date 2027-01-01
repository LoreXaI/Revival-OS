/* Compile as a single translation unit with -ffunction-sections and --gc-sections.
 * Compile storage-layout's types and pure helpers first. All I/O performed
 * by storage-identify.h below is then replaced by in-memory doubles. */
#define main unused_storage_cli
#define REVIVAL_STORAGE_IDENTIFY_H
#include "storage-layout.c"
#undef REVIVAL_STORAGE_IDENTIFY_H
#undef main
#include <assert.h>
#include <linux/hdreg.h>
#include <sys/resource.h>
#include "../storage-protection/admission.h"

#define KEY "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
#define REV "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
#define OTHER "cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc"
static const char *scenario;
static unsigned reads, opens, probes;
static uint64_t ticks=100000;
#define CASE(x) equals(scenario,x)

static void fake_inventory(struct inventory *inv,json_t **unused)
{
    (void)unused;
    static struct partition parts[2]={{.number=3,.device=42,.size=80*MIB},
                                      {.number=3,.device=43,.size=80*MIB}};
    inv->managed=MANAGED_MOUNTED;
    inv->physical_controller=inv->state_verified=inv->complete=true;
    strcpy(inv->revision,REV);
    inv->count=2;
    for (int i=0;i<2;i++) {
        struct disk *d=&inv->disks[i];
        d->sequence=41+i;
        d->size=100*MIB;
        d->logical=512; d->physical=4096;
        d->parts_complete=d->internal=true;
        d->count=1; d->parts=parts+i;
        strcpy(d->port,i?"ata1":"ata4");
        snprintf(d->path,sizeof(d->path),"/sys/devices/pci/%s/ata%d/host1/block/sdb",
                 CASE("bdf")?"0000:03:00.0":"0000:01:00.0",i?1:4);
        strcpy(d->id,i?OTHER:KEY);
        inv->members[1-i]=d;
    }
    if (CASE("incomplete")) inv->members[0]=NULL;
}

static json_t *fake_key(const struct disk *d)
{
    bool second=d->sequence==42;
    return json_pack("{s:i,s:s}","sata_port",second && !CASE("duplicate")?2:1,
                     "smart_identity",second && !CASE("wwid")?OTHER:KEY);
}

static bool fake_scalar(const char *dir,const char *name,char *out,size_t cap)
{
    (void)dir;
    const char *v=NULL;
    if (equals(name,"lcd-hardware")) v=CASE("lcd")?"other":"qu43-v1.3-a125-uart0";
    if (equals(name,"state")) v="REVIVAL_THERMAL_CHECK observed fan-write=submitted sensor=ok mC=32000 level=medium uptime_s=99";
    if (equals(name,"md/level")) v="raid1";
    if (equals(name,"md/raid_disks")) v="2";
    if (equals(name,"md/degraded")) v=CASE("degraded")?"1":"0";
    if (equals(name,"md/array_state")) v="clean";
    if (equals(name,"md/sync_action")) v=CASE("resync") && reads>=2?"resync":"idle";
    if (equals(name,"md/rd0/state") || equals(name,"md/rd1/state")) v="in_sync";
    if (equals(name,"device/state")) v="running";
    if (equals(name,"device/power/runtime_status")) v=CASE("suspend")?"suspended":"active";
    assert(v && strlen(v)<cap);
    strcpy(out,v);
    return true;
}

static bool fake_private(const char *path,char *out,size_t n,bool more)
{
    assert(!more);
    if (strstr(path,"storage-identify")) {
        assert(n>60);
        if (CASE("absent")) return false;
        strcpy(out,CASE("bad_profile")?"bad":"v1 qu43-v1.3-a125-uart0 0000:01:00.0 1,2");
        return true;
    }
    assert(strstr(path,"power-1"));
    if (!CASE("cached")) return false;
    strcpy(out,"41 x standby 0 w" KEY " 99 0 null - 1 0 0 null 1 1");
    return true;
}

static int fake_open(const char *path,int flags)
{
    assert((flags&O_ACCMODE)==O_RDONLY);
    if (strstr(path,"compatible")) return 5;
    assert(equals(path,RAIDLK) || equals(path,POWERLK));
    return 6;
}

static ssize_t fake_read(int fd,char *out,size_t n)
{
    static const char dt[]="qnap,ts419\0marvell,kirkwood";
    assert(fd==5 && n>=sizeof(dt));
    memcpy(out,dt,sizeof(dt));
    return CASE("dt")?0:(ssize_t)sizeof(dt);
}

static bool fake_device(const char *path,dev_t *id)
{
    *id=strstr(path,"rd0")?43:42;
    return !CASE("detached");
}

static int fake_block(const struct disk *disk,const struct partition *part,int flags)
{
    assert(disk->sequence==41 && flags==(part?(O_RDONLY|O_DIRECT):O_RDONLY));
    assert(!part || (part->number==3 && part->device==42));
    opens++;
    return part?8:7;
}

static int fake_ioctl(int fd,unsigned int op,void *arg)
{
    if (op==BLKGETDISKSEQ) {
        assert(fd==8);
        if (CASE("late")) ticks+=21;
        *(uint64_t *)arg=CASE("swap") && reads>=3?42:41;
        return 0;
    }
    assert(op==HDIO_DRIVE_CMD && fd==7);
    unsigned char *a=arg;
    assert(a[0]==WIN_CHECKPOWERMODE1 && !a[1] && !a[2] && !a[3]);
    probes++;
    if (CASE("ata_error")) return -1;
    if (CASE("untouched")) return 0;
    a[0]=CASE("fault")?0x51:0x50;
    if (CASE("nv_down") || CASE("nv_up") || CASE("idle_a") || CASE("idle_b") || CASE("idle_c")) {
        a[2]=CASE("nv_down")?0x40:CASE("nv_up")?0x41:CASE("idle_a")?0x81:CASE("idle_b")?0x82:0x83;
        return 0;
    }
    a[2]=CASE("unknown")?0x12:CASE("stuck") || (CASE("sleep") && probes==1)?0:0xff;
    return 0;
}

static ssize_t fake_pread(int fd,void *buf,size_t n,off_t pos)
{
    assert(fd==8 && n==4096 && (uintptr_t)buf%4096==0);
    assert(pos==(off_t)((((CASE("sleep") || CASE("stuck"))?7:8)+reads)*MIB));
    memset(buf,0x71,n);
    reads++;
    if (CASE("slow")) ticks+=120;
    return CASE("short")?100:(ssize_t)n;
}

static bool fake_permit(struct revival_ticket *t)
{
    strcpy(t->proof,CASE("hold")?"v1 1 1 99 0 0 1 0 0":"v1 1 1 99 0 0 0 0 0");
    return !CASE("pending");
}

static bool fake_present(const char *name)
{
    return (CASE("alert") && reads==2 && strstr(name,"active-alert")) ||
           (CASE("cooldown") && strstr(name,"identify.json")) ||
           (CASE("maintenance") && strstr(name,"maintenance"));
}

#define scalar fake_scalar
#define read_private_line fake_private
#define has_marvell_controller(path) (!CASE("pci"))
#define open fake_open
#define read fake_read
static int fake_close(int fd) { (void)fd; return 0; }
#define close fake_close
#define flock(fd,mode) (CASE("busy")?-1:0)
#define number(dir,name,out) (*(out)=equals(name,"threshold")?(CASE("hot")?30000:80000):41,true)
#define clock_gettime(id,t) ((t)->tv_sec=ticks/1000,(t)->tv_nsec=ticks%1000*1000000,0)
#define clock_nanosleep(id,mode,t,r) (ticks=(t)->tv_sec*1000+(t)->tv_nsec/1000000,0)
#define uptime_seconds() (ticks/1000)
#define pread fake_pread
#define ioctl fake_ioctl
#define directory(...) 3
#define open_lock_at(...) (CASE("locked")?-1:4)
#define setrlimit(r,s) ((void)(s),0)
#define revival_permit fake_permit
#define revival_revalidate(t) (!(CASE("revoked") && reads>=1))
#define inventory_read fake_inventory
#define display_key fake_key
#define device_id fake_device
#define open_block fake_block
#define path_present fake_present
#define replacement_pending(...) false
#define save_record(...) (!CASE("rate_error"))
#define load_record(...) json_pack("{s:i}","until",102)
#include "storage-identify.h"

static void report(void)
{
    fprintf(stderr,"%u %u %u\n",reads,probes,opens);
}

int main(int argc,char **argv)
{
    assert(argc==4);
    scenario=argv[1];
    atexit(report);
    if (equals(argv[2],"status")) {
        struct inventory inv={0};
        fake_inventory(&inv,NULL);
        json_t *disks=json_array();
        for (size_t i=0;i<inv.count;i++) json_array_append_new(disks,fake_key(&inv.disks[i]));
        json_t *status=json_object();
        identify_capabilities(&inv,disks,status);
        if (CASE("budget")) {
            char payload[8001];
            memset(payload,'x',sizeof(payload)-1);
            payload[8000]=0;
            json_object_set_new(status,"payload",json_string(payload));
            json_object_set(status,"disks",disks);
            finish_response(OK,status,disks);
        }
        finish(OK,status);
    }
    json_t *body=json_loads(argv[3],JSON_REJECT_DUPLICATES,NULL);
    identify_response(body);
    return 1;
}
