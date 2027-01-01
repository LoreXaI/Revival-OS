/* Included by smart-admin.c only for the autonomous renewal experiment.
 * This control path is independent of SMART acquisition. It never runs
 * upstream shell text or imports anything into a system keyring. */
#define UPSTREAM "https://raw.githubusercontent.com/smartmontools/smartmontools/main/src/update-smart-drivedb.in"
#define RENEW "/usr/libexec/revival/verify-renewal"
#define CERT_MAX 24576
#define CERT_STORE STORE "/certificate.asc"
static char pending_cert[CERT_MAX+1];

static long long certify(const char *asc)
{
    if (!asc || !*asc || !publish(RAM,RAM "/candidate.asc",asc,strlen(asc))) return 0;
    int fd=open(RAM "/.expiry",O_RDWR|O_CREAT|O_TRUNC|O_NOFOLLOW|O_CLOEXEC,0600);
    if (fd<0) return 0;
    unlink(RAM "/.expiry");
    char *const argv[]={RENEW,NULL};
    char exp[32]={0};
    bool ok=!command(argv,fd);
    ssize_t n=pread(fd,exp,sizeof(exp)-1,0);
    close(fd);
    if (!ok || n<=1 || n>12 || exp[n-1]!='\n' || strspn(exp,"0123456789")!=(size_t)n-1) return 0;
    return strtoll(exp,NULL,10);
}

static bool extract(const char *text)
{
    static const char start[]="-----BEGIN PGP PUBLIC KEY BLOCK-----\n";
    static const char end[]="\n-----END PGP PUBLIC KEY BLOCK-----\n";
    const char *a=strstr(text,start);
    if (!a || (a!=text && a[-1]!='\n') || strstr(a+1,start)) return false;
    const char *b=strstr(a,end);
    if (!b || strstr(b+1,end)) return false;
    size_t n=b-a+sizeof(end)-1;
    if (n>CERT_MAX) return false;
    memcpy(pending_cert,a,n);
    pending_cert[n]=0;
    return true;
}

/* Revalidate the actual certificate on each administrative use. An
 * expired saved certificate must not prevent a later manual renewal. */
static bool choose_key(bool online)
{
    char exp[32], previous[CERT_MAX+1];
    struct stat st;
    if (load(KEY ".expires",exp,24)<=0) return false;
    long long floor=strtoll(exp,NULL,10);
    if (floor<=1546028693) return false;
    bool saved=!lstat(CERT_STORE,&st);
    if (!saved && errno!=ENOENT) return false;
    if (saved) {
        if (load(CERT_STORE,previous,CERT_MAX)<=0) return false;
        long long old=certify(previous);
        if (!old && !online) return false;
        if (old>floor) floor=old;
        if (old>=floor && old>time(NULL)) keyring=RAM "/verified.gpg";
    }
    if (!online) return floor>time(NULL) && (!saved || keyring!=root_key);
    static char source[131073];
    if (!fetch(UPSTREAM,source,sizeof(source)-1) || !extract(source)) return false;
    long long fresh=certify(pending_cert);
    if (fresh<floor || fresh<=time(NULL)) return false;
    keyring=RAM "/verified.gpg";
    if (fresh==floor && (!saved || !strcmp(previous,pending_cert))) pending_cert[0]=0;
    return true;
}

static bool persist_certificate(void)
{
    return !*pending_cert || (!RUN("/usr/sbin/revival-state","require") &&
           publish(STORE,CERT_STORE,pending_cert,strlen(pending_cert)));
}
