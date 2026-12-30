/* Admission for a single cold metadata transaction. Hold is also honoured
 * by startup, supervise and scheduled maintenance across a reboot. */
static bool bbl_services(int state,int archive,json_t *intent)
{
    char contents[2048];
    int fd=openat(state,HOLD,O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);
    if (fd<0) return false;
    ssize_t n=read(fd,contents,sizeof(contents));
    struct stat st;
    bool ok=owned_file(fd,S_IFREG,0600,sizeof(contents)-1) && n>0 &&
        fstat(fd,&st)==0 && n==st.st_size;
    close(fd);
    if (!ok) return false;
    char hex[65];
    digest(contents,(size_t)n,hex);
    if (json_object_set_new(intent,"services_sha256",json_string(hex))<0 ||
        !save_record(archive,"intent",intent)) return false;
    fd=openat(archive,"services",O_CREAT|O_EXCL|O_WRONLY|O_NOFOLLOW|O_CLOEXEC,0600);
    if (fd<0) return false;
    ok=write(fd,contents,n)==n && fsync(fd)==0;
    return close(fd)==0 && ok && fsync(archive)==0;
}

static bool bbl_saved(int state,int archive,json_t *intent)
{
    char services[2048],hold[2048];
    json_auto_t *latest=load_record(state,BBL_INDEX);
    json_auto_t *pending=load_record(state,PENDING);
    return p2_verified() && json_equal(latest,intent) && json_equal(pending,intent) &&
        bbl_archive_ok(archive,intent) &&
        bbl_arch_read(archive,"services",services,sizeof(services)-1,true) &&
        bbl_arch_read(state,HOLD,hold,sizeof(hold)-1,true) && equals(services,hold);
}

static bool bbl_offline(const struct operation *op,int state,int archive,
                        const char *path,json_t *job,json_t *intent)
{
    struct disk members[]={*op->disks[0],*op->disks[1]};
    char status[16],token[65],paths[2][32],uuid[48];
    int fds[2]={-1,-1};
    if (!phase(state,job,"saving","Conservazione dei metadati dei due membri.") ||
        !p2_verified() || !bbl_space(state) || !primary_slot_free() || !primary_data_unmounted() ||
        !bbl_services(state,archive,intent) || !bbl_meta(op,"save",path,status,token) ||
        !equals(status,"legacy") || !equals(token,op->bbl_token) ||
        !bbl_archive_ok(archive,intent) || !save_record(state,BBL_INDEX,intent) || !managed_member_paths(op,fds,paths) ||
        !bbl_controllers() || !p2_verified() || !bbl_space(state) ||
        !primary_slot_free() || !primary_data_unmounted() || path_present(STATE "/" PENDING) ||
        !save_record(state,PENDING,intent) || !bbl_saved(state,archive,intent) ||
        !phase(state,job,"updating","Attivazione del registro sui membri in sola lettura."))
        return false;
    snprintf(uuid,sizeof(uuid),"--uuid=%s",op->md_uuid);
    /* Same guarded sysfs window as recovery. Only fixed argv, and the
     * timeout for mdadm expires inside the scope of the restore trap. */
    const char *const command[]={"/bin/sh","-ec",
        ". /usr/libexec/revival/storage-raid-common.sh\n"
        "with_writable_sysfs /bin/busybox timeout -k 3 120 \"$@\"",
        "bbl",mdadm_path(),"--assemble","--readonly","--config=/dev/null",
        "--update=bbl",uuid,"/dev/md0",paths[0],paths[1],NULL};
    bool ok=run(command,-1,150)==0;
    for (int i=0;i<2;i++) {
        if (fsync(fds[i])<0) ok=false;
        if (close(fds[i])<0) ok=false;
    }
    char mode[32];
    int fd=open_managed_device(members,op,O_RDONLY|O_EXCL);
    if (fd<0) return false;
    ok=ok && scalar(MD_SYS,"md/array_state",mode,sizeof(mode)) && equals(mode,"readonly") &&
        exact_signature(fd,1,"ext4",op->fs_uuid);
    close(fd);
    if (!stop_expected_array(members,op) || !ok ||
        !phase(state,job,"verifying","Rilettura delle due riserve e confronto con le copie originali.") ||
        !bbl_meta(op,"verify",path,status,token) || !equals(status,"ready") ||
        !equals(token,op->bbl_token) || !primary_slot_free() || !p2_verified())
        return false;
    return save_record(archive,"verified",intent) && bbl_saved(state,archive,intent) &&
        unlinkat(state,PENDING,0)==0 && fsync(state)==0;
}

static bool bbl_work(const struct operation *op,int state,int runtime,int power,json_t *job)
{
    const char *id=field(job,"id");
    char path[128],status[16],token[65];
    snprintf(path,sizeof(path),BBL_DIR "%s",id);
    json_auto_t *intent=json_pack("{s:s,s:s,s:s,s:s,s:s,s:s,s:s,s:s,s:s}",
        "mode",op->name,"array_uuid",op->md_uuid,"filesystem_uuid",op->fs_uuid,
        "id",id,"token",op->bbl_token,"boot",field(job,"boot"),"mdadm","4.3",
        "a",op->disks[0]->id,"b",op->disks[1]->id);
    if (!intent || !phase(state,job,"validating","Verifica del volume, dei membri e della chiavetta.") ||
        !p2_verified() || !bbl_space(state) || !bbl_idle() || !bbl_controllers() ||
        mkdir(path,0700)<0 || fsync(state)<0) return false;
    int archive=directory(path,false);
    if (archive<0 || !save_record(archive,"intent",intent) ||
        !phase(state,job,"stopping","Salvataggio dei servizi e arresto degli accessi al volume."))
        return false;
    const char *const stop[]={MANAGED_HELPER,"unmount",op->md_uuid,op->fs_uuid,NULL};
    const char *const recover[]={MANAGED_HELPER,"bbl-recover",op->md_uuid,op->fs_uuid,NULL};
    const char *const mount[]={MANAGED_HELPER,"bbl-mount",op->md_uuid,op->fs_uuid,NULL};
    if (!phase(state,job,"unmounting","Smontaggio del volume e arresto del RAID.")) return false;
    if (run(stop,-1,900)!=0) {
        if (flock(power,LOCK_SH|LOCK_NB)==0) run(recover,-1,120);
        return false;
    }
    if (unlinkat(runtime,BBL_CACHE,0)<0 && errno!=ENOENT) return false;
    int lock=open_lock_at(AT_FDCWD,RAIDLK);
    if (lock<0) return false;
    bool ok=bbl_offline(op,state,archive,path,job,intent);
    close(lock);
    if (!ok || flock(power,LOCK_SH|LOCK_NB)<0 ||
        !phase(state,job,"assembling","Riassemblaggio affidato al gestore del volume.") ||
        run(mount,-1,900)!=0 ||
        !phase(state,job,"restoring","Controllo della modalità di accesso e della ripresa dei servizi.") ||
        path_present(STATE "/" HOLD) || path_present(STATE "/storage-layout-resume") ||
        !bbl_idle() || !bbl_meta(op,"plan","-",status,token) ||
        !equals(status,"ready") || !equals(token,op->bbl_token)) return false;
    struct inventory after={0};
    inventory_read(&after,NULL);
    json_auto_t *sample=json_pack("{s:s,s:s}","revision",after.revision,"status","ready");
    return after.managed==MANAGED_MOUNTED && equals(after.md_uuid,op->md_uuid) &&
        equals(after.fs_uuid,op->fs_uuid) && after.managed_mount_rw==op->bbl_rw &&
        after.managed_owner_rw==op->bbl_rw && sample && save_record(runtime,BBL_CACHE,sample) &&
        save_record(archive,"completed",intent);
}

/* Explicit, local, supervised recovery. Never replay a BBL update or restore
 * a superblock. Clear only our own pending marker, leaving the volume held.
 * A subsequent mount goes through the normal guarded path. */
static int bbl_reconcile(void)
{
    int runtime=directory(RUNTIME,true);
    int state=open(STATE,O_RDONLY|O_DIRECTORY|O_CLOEXEC|O_NOFOLLOW);
    if (runtime<0 || state<0 || open_lock_at(AT_FDCWD,POWERLK)<0 ||
        open_lock_at(runtime,"lock")<0 || open_lock_at(AT_FDCWD,RAIDLK)<0 ||
        flock(state,LOCK_EX|LOCK_NB)<0 || !p2_verified() || !bbl_space(state) ||
        !bbl_controllers() || !primary_slot_free() || !primary_data_unmounted() ||
        !swap_idle() || replacement_pending("primary") || boot_owned("primary") ||
        path_present(STATE "/storage-layout-resume")) return CONFLICT;
    struct inventory inv={0};
    inventory_read(&inv,NULL);
    json_auto_t *pending=load_record(state,PENDING);
    json_auto_t *latest=load_record(state,BBL_INDEX);
    const char *id=field(pending,"id");
    if (!lower_hex(id,32) || !json_equal(pending,latest) ||
        !equals(field(pending,"mode"),"enable-bbl") || inv.managed!=MANAGED_UNMOUNTED ||
        !equals(field(pending,"array_uuid"),inv.md_uuid) ||
        !equals(field(pending,"filesystem_uuid"),inv.fs_uuid)) return CONFLICT;
    char path[128],status[16],token[65];
    snprintf(path,sizeof(path),BBL_DIR "%s",id);
    int dir=directory(path,false);
    json_auto_t *intent=load_record(dir,"intent");
    if (dir<0 || !json_equal(pending,intent) || !bbl_saved(state,dir,intent)) return CONFLICT;
    struct operation op={.md_uuid=inv.md_uuid,.part=3};
    if (!bbl_members(&inv,&op,true) || !bbl_meta(&op,"reconcile",path,status,token) ||
        !equals(token,field(intent,"token")) || !primary_slot_free() ||
        !(equals(status,"legacy") || equals(status,"ready") || equals(status,"mixed")))
        return CONFLICT;
    json_auto_t *result=json_pack("{s:s,s:s}","id",id,"bbl",status);
    if (!result || !save_record(dir,"reconciled",result) || !bbl_saved(state,dir,intent) ||
        unlinkat(state,PENDING,0)!=0 || fsync(state)<0) return UNAVAILABLE;
    puts(status);
    return OK;
}
