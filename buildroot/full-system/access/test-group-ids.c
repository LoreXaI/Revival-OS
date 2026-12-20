/* Host-only unit tests using the real account parser and edit operations.
 * Link with -Wl,--wrap=getgrgid,--wrap=getgrnam to isolate host NSS. */
#define main accounts_entry
#include "revival-accounts.c"
#undef main
#include <assert.h>

static unsigned occupied;
struct group *__wrap_getgrgid(gid_t gid)
{
    static struct group local;
    return gid==occupied ? &local : NULL;
}

struct group *__wrap_getgrnam(const char *name)
{
    (void)name;
    return NULL;
}

static bool ids(struct accounts *db,const char *text)
{
    FILE *f=fmemopen((void *)text,strlen(text),"r");
    assert(f);
    bool ok=read_ids(f,db);
    assert(!fclose(f));
    return ok;
}

static bool parse(struct accounts *db,const char *text)
{
    FILE *f=fmemopen((void *)text,strlen(text),"r");
    assert(f);
    bool ok=read_group(f,db);
    assert(!fclose(f));
    return ok;
}

static void change(struct accounts *db,const char *action,const char *name,const char *expected)
{
    const char *error=NULL;
    json_auto_t *request=json_pack("{s:s,s:s}","name",name,"revision",db->revision);
    assert(request);
    int rc=modify(db,action,request,&error);
    if (expected) assert(rc==3 && !strcmp(error,expected));
    else assert(!rc);
}

static struct accounts saturated(void)
{
    struct accounts db={0};
    char legacy[512];
    int used=snprintf(legacy,sizeof(legacy),"revival-admin:x:3100:\n");
    for (unsigned i=1;i<16;i++)
        used+=snprintf(legacy+used,sizeof(legacy)-used,"old%u:%c:%u:\n",i,i==1?'x':'!',3100+i);
    assert(parse(&db,legacy));
    return db;
}

static void lifecycle(void)
{
    struct accounts db=saturated();
    change(&db,"group-create","old4","identity_conflict");
    occupied=3116;
    change(&db,"group-create","fresh","identity_conflict");
    assert(!db.issued && db.groups==16);
    occupied=0;
    for (unsigned i=0;i<14;i++) {
        char name[16];
        snprintf(name,sizeof(name),"fresh%u",i);
        change(&db,"group-create",name,NULL);
        assert(db.group[16+i].gid==3116+i);
    }
    change(&db,"group-create","excess","group_limit");
    change(&db,"group-remove","fresh4",NULL);
    assert(db.groups==29 && db.group[20].gid==3121);
    change(&db,"group-create","fresh4","identity_conflict");
    change(&db,"group-create","replacement",NULL);
    assert(db.group[29].gid==3130 && !db.group[29].membership);
    change(&db,"group-remove","replacement",NULL);
    for (unsigned i=3131;i<=3355;i++) {
        char name[16];
        snprintf(name,sizeof(name),"slot%u",i);
        change(&db,"group-create",name,NULL);
        assert(db.group[29].gid==i);
        change(&db,"group-remove",name,NULL);
    }
    assert(db.issued==240);
    change(&db,"group-create","exhausted","group_limit");
}

static bool compatible_base(const struct accounts *db,const char *text)
{
    FILE *f=fmemopen((void *)text,strlen(text),"r");
    assert(f);
    bool ok=identity_collisions(f,GR,db);
    assert(!fclose(f));
    return ok;
}

static void interrupted_create(void)
{
    struct accounts db=saturated();
    assert(ids(&db,"v1:1\n3116:interrupted\n"));
    change(&db,"group-create","interrupted","identity_conflict");
    change(&db,"group-create","next",NULL);
    assert(db.group[16].gid==3117);
    change(&db,"group-remove","next",NULL);
    assert(db.groups==16 && db.group[15].gid==3115);
    assert(compatible_base(&db,"unrelated:x:123:\n"));
    assert(!compatible_base(&db,"NEXT:x:123:\n"));
    assert(!compatible_base(&db,"unrelated:x:3117:\n"));
    assert(!compatible_base(&db,"unrelated:x:3116:\n"));
}

int main(void)
{
    lifecycle();
    interrupted_create();
    const char *bad[]={
        "v1:0\n", "v2:1\n3116:test\n", "v1:241\n", "v1:1\n3117:wrong\n",
        "v1:1\n3116:old2\n", "v1:2\n3116:repeat\n3117:repeat\n",
        "v1:2\n3116:truncated\n", "v1:1\n3116:truncated", "v1:1\n3116:root\n",
        "v1:1\n3116:extra\n3117:undeclared\n", "v1:1\n3116:invalid:name\n"
    };
    for (size_t i=0;i<sizeof(bad)/sizeof(*bad);i++) {
        struct accounts db=saturated();
        assert(!ids(&db,bad[i]));
    }
    struct accounts db={0};
    assert(!parse(&db,"revival-admin:x:3100:\ntest:!:3116:\n"));
    assert(!parse(&db,"revival-admin:x:3100:\ntest:x:3356:\n"));
    assert(!parse(&db,"revival-admin:x:3100:\ntest:x:3116:\nagain:x:3116:\n"));
    puts("PASS native group limits, retirement, interrupted reservation and malformed records");
}
