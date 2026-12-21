/* Only for the storage-protection contract at 5585262. No lock is taken.
 * Refuse unresolved work, even if the previous gate would allow admission. */
#define PROTECT "run/revival-storage-protection/"
static bool settled(int fd)
{
    return presence(fd,PROTECT "pending")==ABSENT &&
           presence(fd,PROTECT "overflow")==ABSENT;
}

static const char *observe(const struct guard *g,struct response *r)
{
    if(!settled(g->fd)) return "storage";
    int gate=regular(g->fd,PROTECT "gate",O_NOFOLLOW);
    if(gate<0) return "storage";
    struct stat held,live;
    const char *error=sample_body(g,r);
    bool stable=!fstat(gate,&held) &&
        !fstatat(g->fd,PROTECT "gate",&live,AT_SYMLINK_NOFOLLOW) &&
        held.st_dev==live.st_dev && held.st_ino==live.st_ino &&
        settled(g->fd);
    if(close(gate) || !stable) return "storage";
    return error;
}
