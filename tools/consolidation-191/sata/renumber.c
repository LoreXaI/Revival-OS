/* Only synthetic relative files. Override the canonical driver lookup. */
#define main storage_layout_main
#define realpath fixture_driver
#include "storage-layout.c"
#undef realpath
#undef main
#include <assert.h>

static int wrong;
char *fixture_driver(const char *source, char *target)
{
    assert(equals(source,"pcitest/devices/0000:01:00.0/driver"));
    return strcpy(target,wrong ? "/sys/bus/platform/drivers/sata_mv" : "/sys/bus/pci/drivers/sata_mv");
}
static void put(const char *path, const char *data)
{
    FILE *f=fopen(path,"w");
    assert(f && fprintf(f,"%s\n",data)>0 && fclose(f)==0);
}
int main(void)
{
    const char *pci="pcitest/devices/0000:01:00.0";
    assert(!mkdir("pcitest",0700) && !mkdir("pcitest/devices",0700) && !mkdir(pci,0700));
    put("pcitest/devices/0000:01:00.0/vendor","0x11ab");
    put("pcitest/devices/0000:01:00.0/device","0x7042");
    struct disk d={0};
    const char *names[]={"sda","sdc","sdab"};
    int n=0;
    for (unsigned i=1;i<=6;i++) for(unsigned j=0;j<3;j++) {
        char label[32];
        snprintf(label,sizeof(label),"ata%u",i);
        strcpy(d.name,names[j]);
        snprintf(d.path,sizeof(d.path),"%s/%s/host%u/target7:0:0/7:0:0:0/block/%s",pci,label,9-i,d.name);
        assert(disk_name(d.name) && stage_controller(&d) && equals(d.port,label));
        n++;
    }
    wrong=1; assert(!stage_controller(&d)); wrong=0;
    put("pcitest/devices/0000:01:00.0/device","0x7043"); assert(!stage_controller(&d));
    put("pcitest/devices/0000:01:00.0/device","0x7042");
    strcpy(d.path,"pcitest/devices/0000:01:00.0/usb1/ata5/host8/block/sdb"); assert(!stage_controller(&d));
    strcpy(d.path,"pcitest/devices/platform/ata1/host1/block/sdb"); assert(!stage_controller(&d));
    d.port[0]=0;
    strcpy(d.path,"pcitest/devices/0000:01:00.0/host8/block/sdb"); assert(!stage_controller(&d));
    printf("PASS %d PCI permutations, 5 exclusions\n",n);
}
