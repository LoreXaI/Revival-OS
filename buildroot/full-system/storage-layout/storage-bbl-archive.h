/* Included by storage-bbl-plan.h. Validate only private p2 evidence, never
 * reopen a disk to export the metadata witness. */
static bool bbl_arch_read(int dir,const char *name,void *buf,size_t max,bool text)
{
    int fd=openat(dir,name,O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);
    if (fd<0) return false;
    struct stat st;
    bool ok=owned_file(fd,S_IFREG,0600,max) && fstat(fd,&st)==0 &&
        st.st_size>0 && st.st_size<=(off_t)max &&
        read(fd,buf,max)==st.st_size;
    if (close(fd)<0 || !ok) return false;
    if (!text) return st.st_size==(off_t)max;
    char *s=buf;
    if (s[st.st_size-1]!='\n' || memchr(s,'\0',st.st_size)) return false;
    s[st.st_size]='\0';
    return true;
}

static bool bbl_arch_services(int dir,json_t *index)
{
    char data[2048],sha[65];
    if (!bbl_arch_read(dir,"services",data,sizeof(data)-1,true)) return false;
    digest(data,strlen(data),sha);
    if (!equals(sha,field(index,"services_sha256"))) return false;
    char *line=data;
    char *head=strsep(&line,"\n");
    const char *keys[]={"array_uuid","filesystem_uuid","boot"};
    for (size_t i=0;i<3;i++)
        if (!equals(strsep(&head," "),field(index,keys[i]))) return false;
    char *disks[2];
    for (size_t i=0;i<2;i++) {
        char *d=disks[i]=strsep(&head," ");
        char *seq=strsep(&head," ");
        uint64_t n;
        if (!d || strncmp(d,"sd",2) || strlen(d)<3 || strlen(d)>5 ||
            strspn(d+2,"abcdefghijklmnopqrstuvwxyz")!=strlen(d)-2 ||
            !seq || !uint_value(seq,&n) || !n) return false;
    }
    if (head || equals(disks[0],disks[1])) return false;
    /* Snapshot order follows storage-layout-managed, one entry per launcher. */
    const char *known[]={"rw","smb-ro","smb-rw","nfs-ro","nfs-rw","rtorrent","amule","sftp","media"};
    size_t i=0;
    while (line && *line) {
        char *entry=strsep(&line,"\n");
        while (i<sizeof(known)/sizeof(*known) && !equals(known[i],entry)) i++;
        if (i==sizeof(known)/sizeof(*known)) return false;
        i+=(i==1 || i==3) ? 2 : 1;
    }
    return true;
}

static bool bbl_archive_ok(int dir,json_t *index)
{
    static const char *const keys[]={"id","mode","mdadm","array_uuid","filesystem_uuid",
        "boot","a","b","token","services_sha256"};
    if (dir<0 || !owned_file(dir,S_IFDIR,0700,0) || json_object_size(index)!=sizeof(keys)/sizeof(*keys))
        return false;
    for (size_t i=0;i<sizeof(keys)/sizeof(*keys);i++)
        if (!strict_string(index,keys[i])) return false;
    json_auto_t *intent=load_record(dir,"intent");
    if (!json_equal(index,intent) || !lower_hex(field(index,"id"),32) ||
        !equals(field(index,"mode"),"enable-bbl") || !equals(field(index,"mdadm"),"4.3") ||
        !uuid_text(field(index,"array_uuid"),true) || !uuid_text(field(index,"filesystem_uuid"),false) ||
        !uuid_text(field(index,"boot"),false) || !lower_hex(field(index,"a"),64) ||
        !lower_hex(field(index,"b"),64) || equals(field(index,"a"),field(index,"b")) ||
        !lower_hex(field(index,"token"),64) || !bbl_arch_services(dir,index)) return false;
    char text[512],header[128],*rest=text;
    snprintf(header,sizeof(header),"BBL1 %s %s",field(index,"token"),field(index,"array_uuid"));
    if (!bbl_arch_read(dir,"manifest",text,sizeof(text)-1,true) ||
        !equals(strsep(&rest,"\n"),header)) return false;
    const char *names[]={"role0.bin","role1.bin"};
    /* Reconstruct the canonical identity from storage-bbl-meta.c. The
     * independent hashes in the manifest alone do not bind role order. */
    unsigned char key[2*(8+96+32+4+16+1)],*out=key;
    for (unsigned i=0;i<2;i++) {
        unsigned char bytes[8192];
        char sha[65];
        char *row=strsep(&rest,"\n");
        if (!equals(strsep(&row," "),names[i]) || !bbl_arch_read(dir,names[i],bytes,sizeof(bytes),false))
            return false;
        char *capacity=strsep(&row," "), *position=strsep(&row," ");
        uint64_t sectors,offset,observed=0;
        digest(bytes,sizeof(bytes),sha);
        for (unsigned j=0;j<8;j++)
            observed|=(uint64_t)bytes[4096+144+j]<<(8*j);
        if (!capacity || !position || !uint_value(capacity,&sectors) || sectors<128 ||
            sectors>INT64_MAX/512 || !uint_value(position,&offset) ||
            offset!=((sectors-16)&~UINT64_C(7)) || observed!=offset || !equals(row,sha))
            return false;
        const unsigned char *sb=bytes+4096;
        for (unsigned j=0;j<8;j++) *out++=(unsigned char)(sectors>>(8*j));
        memcpy(out,sb+4,96); out+=96;
        memcpy(out,sb+128,32); out+=32;
        memcpy(out,sb+160,4); out+=4;
        memcpy(out,sb+168,16); out+=16;
        *out++=(unsigned char)i;
    }
    char token[65];
    digest(key,sizeof(key),token);
    return rest && !*rest && equals(token,field(index,"token"));
}
