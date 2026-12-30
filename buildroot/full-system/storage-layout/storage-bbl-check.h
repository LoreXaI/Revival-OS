static bool bbl_idle(void)
{
    char action[32],level[32];
    uint64_t n;
    return scalar(MD_SYS,"md/level",level,sizeof(level)) && equals(level,"raid1") &&
        number(MD_SYS,"md/raid_disks",&n) && n==2 &&
        number(MD_SYS,"md/degraded",&n) && !n &&
        scalar(MD_SYS,"md/sync_action",action,sizeof(action)) && equals(action,"idle") &&
        number(MD_SYS,"md/mismatch_cnt",&n) && !n &&
        scalar(MD_SYS,"md/reshape_position",action,sizeof(action)) && equals(action,"none") &&
        scalar(MD_SYS,"md/resync_start",action,sizeof(action)) && equals(action,"none") &&
        pair_bbl_clear(MD_SYS,"raid1",2);
}

static bool bbl_controllers(void)
{
#ifdef STORAGE_QEMU_FIXTURE
    return !controller_ready();
#else
    return controller_ready() && thermal_ready();
#endif
}

static bool bbl_meta(const struct operation *op,const char *action,const char *dir,
                     char state[16],char token[65])
{
    char paths[2][32],reply[192],uuid[36],extra;
    for (int i=0;i<2;i++) {
        const struct partition *p=find_part(op->disks[i],op->part);
        if (!p) return false;
        int fd=open_block(op->disks[i],p,O_RDONLY);
        if (fd<0) return false;
        close(fd);
        snprintf(paths[i],sizeof(paths[i]),"/dev/%s",p->name);
    }
    const char *const command[]={BBL_META,action,paths[0],paths[1],dir,NULL};
    return capture_probe(command,reply,sizeof(reply))==0 &&
        sscanf(reply,"%15s %64s %35s %c",state,token,uuid,&extra)==3 &&
        lower_hex(token,64) && equals(uuid,op->md_uuid);
}

/* Resolve the two HDDs using the same serial policy as startup, also if
 * the kernel has renumbered devices since the interruption. */
static bool bbl_members(const struct inventory *inv,struct operation *op,bool detached)
{
    char line[512],array[36],fs[37],first[65],second[65],serial[65],extra;
    if (!read_private_line(STATE "/raid-startup",line,sizeof(line),false) ||
        sscanf(line,"readonly %35s %36s %64s %64s %c",array,fs,first,second,&extra)!=4 ||
        !equals(array,inv->md_uuid) || !equals(fs,inv->fs_uuid) || equals(first,second)) return false;
    unsigned seen=0;
    for (size_t i=0;i<inv->count;i++) {
        const struct disk *disk=&inv->disks[i];
        if (!disk->internal || (!detached && !original_member(inv,disk))) continue;
        if (!primary_serial(disk,serial)) return false;
        int role=equals(first,serial) ? 0 : equals(second,serial) ? 1 : -1;
        if (role<0) continue;
        if ((seen & (1u<<role)) || (detached && disk->protected) || !find_part(disk,3)) return false;
        if (detached) op->disks[role]=disk;
        seen|=1u<<role;
    }
    return seen==3;
}

static void bbl_plan(const struct inventory *inv,struct operation *op,int runtime,bool commit)
{
    char status[16]="unknown";
    if (!bbl_idle() || !bbl_controllers() || !bbl_members(inv,op,false) || path_present(STATE "/storage-layout-resume") ||
        path_present(STATE "/" HOLD) || inv->managed_mount_rw!=inv->managed_owner_rw ||
        !bbl_meta(op,"plan","-",status,op->bbl_token) || !bbl_idle())
        reject(CONFLICT,"Verifica RAID incompleta. Controlla salute e attività del volume.");
    json_auto_t *sample=json_pack("{s:s,s:s}","revision",inv->revision,"status",status);
    if (!sample || !save_record(runtime,BBL_CACHE,sample))
        reject(UNAVAILABLE,"Stato non registrabile.");
    if (!equals(status,"legacy")) {
        if (commit) reject(CONFLICT,"Stato del registro cambiato.");
        finish(OK,json_pack("{s:i,s:s,s:s}","schema",1,"bbl",status,"array_uuid",op->md_uuid));
    }
    int state=open(STATE,O_RDONLY|O_NOFOLLOW|O_DIRECTORY|O_CLOEXEC);
    if (state<0 || !bbl_space(state)) reject(UNAVAILABLE,"Spazio persistente insufficiente.");
    close(state);
}
