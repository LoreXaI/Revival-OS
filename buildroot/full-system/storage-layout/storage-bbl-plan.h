#include "storage-bbl-archive.h"
/* Included by storage-layout.c. No media access on the inventory path. */
#define BBL_META "/usr/libexec/revival/storage-bbl-meta"
#define BBL_INDEX "storage-bbl-latest"
#define BBL_DIR STATE "/storage-bbl-"
#define BBL_CACHE "bbl.json"

static bool bbl_space(int fd)
{
    struct statvfs v;
    return fstatvfs(fd,&v)==0 && !(v.f_flag&ST_RDONLY) && v.f_frsize &&
        v.f_bavail>1048576/v.f_frsize && v.f_favail>=24;
}

static void bbl_attach(const struct inventory *inv,json_t *managed)
{
    int dir=directory(RUNTIME,false);
    json_auto_t *cached=load_record(dir,BBL_CACHE);
    if (dir>=0) close(dir);
    const char *status="unknown";
    if (equals(field(cached,"revision"),inv->revision) && field(cached,"status"))
        status=field(cached,"status");
    if (inv->managed==MANAGED_MOUNTED) {
        enum bbl_status risk=bbl_scan(MD_SYS "/md").status;
        if (risk==BBL_RISK || risk==BBL_OVERLAP) status="risk";
        else if (risk!=BBL_CLEAR) status="unknown";
    }
    json_object_set_new(managed,"bbl",json_string(status));
    json_object_set_new(managed,"bbl_export",json_boolean(path_present(STATE "/" BBL_INDEX)));
}

/* The broker has an 8 KiB response limit. Only export the sealed subset,
 * in independent chunks of a fixed tar stream. No path supplied by a client. */
static void bbl_export(json_t *body,int runtime)
{
    json_t *part=json_object_get(body,"part");
    if (json_object_size(body)!=2 || !json_is_true(json_object_get(body,"bbl_export")) ||
        !json_is_integer(part) || json_integer_value(part)<0 || json_integer_value(part)>255)
        reject(INVALID,"Parte non valida.");
    if (open_lock_at(runtime,"lock")<0 || !p2_verified())
        reject(CONFLICT,"Archiviazione occupata.");
    int state=open(STATE,O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
    json_auto_t *index=load_record(state,BBL_INDEX);
    const char *id=field(index,"id");
    if (!lower_hex(id,32)) reject(UNAVAILABLE,"Archivio non disponibile.");
    char path[128];
    snprintf(path,sizeof(path),BBL_DIR "%s",id);
    int dir=directory(path,false);
    const char *const command[]={"/bin/busybox","tar","-cf","-","-C",path,
        "intent","services","manifest","role0.bin","role1.bin",NULL};
    if (!bbl_archive_ok(dir,index)) reject(UNAVAILABLE,"Archivio incompleto o alterato.");
    int fd=memfd_create("bbl",MFD_CLOEXEC);
    unsigned char chunk[4096],encoded[5500];
    off_t offset=json_integer_value(part)*4096;
    if (fd<0 || run(command,fd,6)!=0) reject(UNAVAILABLE,"Archivio illeggibile.");
    off_t length=lseek(fd,0,SEEK_END);
    ssize_t n=pread(fd,chunk,sizeof(chunk),offset);
    if (length<=offset || length>65536 || n<=0 || (n!=4096 && n!=length-offset) ||
        EVP_EncodeBlock(encoded,chunk,(int)n)<=0) reject(INVALID,"Parte non disponibile.");
    finish(OK,json_pack("{s:i,s:O,s:i,s:s,s:s}","schema",1,"part",part,
        "parts",(int)((length+4095)/4096),"id",id,"data",(char *)encoded));
}
