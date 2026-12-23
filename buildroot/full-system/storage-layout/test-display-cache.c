/* Run under fakeroot in an empty scratch directory. */
#define main storage_layout_main
#include "storage-layout.c"
#undef main
#include <assert.h>

static void fixture(const char *path,const char *value)
{
    FILE *f=fopen(path,"w");
    assert(f && fprintf(f,"%s\n",value)>0 && fclose(f)==0);
}

static json_t *sample(const struct inventory *inv,int dir)
{
    json_t *rows=json_array();
    for (size_t i=0;i<inv->count;i++) json_array_append_new(rows,json_object());
    attach_display_keys(inv,rows,dir);
    return rows;
}

int main(void)
{
    assert(mkdir("ata7",0700)==0 && mkdir("ata7/ata_port",0700)==0);
    assert(mkdir("ata7/ata_port/ata7",0700)==0 && mkdir("ata7/device",0700)==0);
    fixture("ata7/ata_port/ata7/port_no","2");
    fixture("ata7/diskseq","40");
    fixture("ata7/device/wwid","naa.50014ee201230003");
    struct inventory inv={.count=1,.disks={{.internal=true,.path="./ata7/",.port="ata7",.sequence=40,.id="first"}}};
    assert(geteuid()==0);
    int dir=open(".",O_RDONLY|O_DIRECTORY);
    assert(dir>=0);
    json_auto_t *first=sample(&inv,dir);
    json_t *row=json_array_get(first,0);
    assert(json_integer_value(json_object_get(row,"sata_port"))==2);
    char expected[65];
    const char *id="naa.50014ee201230003";
    digest(id,strlen(id),expected);
    assert(equals(field(row,"smart_identity"),expected));
    /* The second status must reuse the cached value without sysfs. */
    assert(unlink("ata7/device/wwid")==0);
    json_auto_t *warm=sample(&inv,dir);
    assert(json_equal(first,warm));
    strcpy(inv.disks[0].id,"replacement");
    inv.disks[0].sequence=41;
    json_auto_t *race=sample(&inv,dir);
    assert(!json_object_size(json_array_get(race,0)));
    fixture("ata7/diskseq","41");
    fixture("ata7/device/wwid","naa.50014ee201230004");
    json_auto_t *second=sample(&inv,dir);
    assert(!json_equal(second,first));
    inv.disks[1]=inv.disks[0];
    strcpy(inv.disks[1].id,"duplicate");
    inv.count++;
    json_auto_t *duplicate=sample(&inv,dir);
    for (size_t i=0;i<2;i++) assert(!field(json_array_get(duplicate,i),"smart_identity"));
    close(dir);
    puts("PASS controller port, WWID, replacement, race and duplicate");
}
