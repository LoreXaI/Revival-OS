/* Manual SMART administration. No device input, no automatic downloads. */
#define _GNU_SOURCE
#include <curl/curl.h>
#include <openssl/evp.h>
#include <errno.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define RAM "/run/revival-drivedb"
#define P2 "/var/lib/revival-state"
#define STORE P2 "/smart-drivedb"
#define KEY "/usr/share/revival/smartmontools.gpg"
#define CA "/etc/ssl/certs/ca-certificates.crt"
#define VERIFY "/usr/bin/gpgv"
#define SMART "/usr/sbin/smartctl"
#define MAINT "/usr/sbin/revival-storage-maintenance"
#define URL "https://raw.githubusercontent.com/smartmontools/smartmontools/refs/heads/drivedb/7.3/smartmontools/drivedb.h"
#define FINGERPRINT "DEC7AE47968B7C875947F2A9EA74AB25721042C5"
#define BASE 5528U
#define MAX_DB (1024U * 1024U)
#define MAX_SIG 4096U

static int fail(int code, const char *why)
{
    printf("{\"ok\":false,\"error\":\"%s\"}\n", why);
    return code;
}

static int command(char *const argv[], int output)
{
    pid_t pid = fork();
    if (pid < 0) return -1;
    if (!pid) {
        int null = open("/dev/null", O_RDWR);
        if (null < 0 || dup2(null, 0) < 0 || dup2(output < 0 ? null : output, 1) < 0 ||
            dup2(null, 2) < 0) _exit(126);
        char *const env[] = {"PATH=/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL=C", NULL};
        execve(argv[0], argv, env);
        _exit(127);
    }
    int status;
    pid_t got;
    do got = waitpid(pid, &status, 0); while (got < 0 && errno == EINTR);
    return got == pid && WIFEXITED(status) ? WEXITSTATUS(status) : -1;
}

#define RUN(...) command((char *const[]){__VA_ARGS__,NULL}, -1)

static int schedule(const char *action)
{
    char *job = !strncmp(action, "smart-short-", 12) ? "smart-short" :
                !strncmp(action, "smart-long-", 11) ? "smart-long" : NULL;
    if (!job) return fail(2,"invalid");
    char *op = !strcmp(action + strlen(job) + 1, "pause") ? "pause" :
               !strcmp(action + strlen(job) + 1, "resume") ? "resume" : NULL;
    if (!op) return fail(2,"invalid");
    int rc = RUN(MAINT, op, job);
    if (rc) return rc == 75 ? fail(3,"busy") : fail(4,"schedule_unavailable");
    puts("{\"ok\":true}");
    return 0;
}

static bool flush_dir(const char *path)
{
    int fd = open(path, O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
    if (fd < 0) return false;
    bool ok = fsync(fd) == 0;
    return close(fd) == 0 && ok;
}

static bool directory(const char *path)
{
    struct stat s;
    if (mkdir(path, 0700) && errno != EEXIST) return false;
    return !lstat(path, &s) && S_ISDIR(s.st_mode) && s.st_uid == 0 && (s.st_mode & 07777) == 0700;
}

static ssize_t load(const char *path, char *out, size_t limit)
{
    struct stat s;
    int fd = open(path, O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK);
    if (fd < 0) return -1;
    ssize_t n = -1;
    if (!fstat(fd, &s) && S_ISREG(s.st_mode) && !s.st_uid && s.st_nlink == 1 && !(s.st_mode & 022) &&
        s.st_size > 0 && s.st_size <= (off_t)limit && read(fd, out, s.st_size) == s.st_size &&
        !memchr(out, '\0', s.st_size)) {
        n = s.st_size;
        out[n] = '\0';
    }
    close(fd);
    return n;
}

/* Always stage on the destination filesystem, with a single writer. */
static bool publish(const char *dir, const char *path, const char *data, size_t size)
{
    char tmp[256];
    snprintf(tmp, sizeof tmp, "%s/.staging", dir);
    if (unlink(tmp) && errno != ENOENT) return false;
    int fd = open(tmp, O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC, 0600);
    if (fd < 0) return false;
    bool ok = write(fd, data, size) == (ssize_t)size && !fsync(fd);
    if (close(fd) || !ok || rename(tmp, path)) {
        unlink(tmp);
        return false;
    }
    return flush_dir(dir);
}

struct payload { char *bytes; size_t length, max; };
static size_t receive(void *data, size_t size, size_t count, void *ctx)
{
    struct payload *p = ctx;
    if (!size || count > (p->max - p->length) / size || memchr(data, 0, size * count)) return 0;
    memcpy(p->bytes + p->length, data, size * count);
    p->length += size * count;
    p->bytes[p->length] = 0;
    return size * count;
}

static bool fetch(const char *url, char *data, size_t limit)
{
    struct payload p = {data, 0, limit};
    CURL *c = curl_easy_init();
    if (!c) return false;
    long status = 0;
#define SET(k,v) (curl_easy_setopt(c, CURLOPT_##k, v) == CURLE_OK)
    bool ok = SET(URL, url) && SET(PROXY, "") && SET(FOLLOWLOCATION, 0L) &&
        SET(SSL_VERIFYHOST, 2L) && SET(SSL_VERIFYPEER, 1L) &&
        SET(CAINFO, CA) &&
        SET(CONNECTTIMEOUT, 3L) && SET(TIMEOUT, 7L) && SET(WRITEFUNCTION, receive) &&
        SET(WRITEDATA, &p) && curl_easy_perform(c) == CURLE_OK &&
        curl_easy_getinfo(c, CURLINFO_RESPONSE_CODE, &status) == CURLE_OK && status == 200 && p.length;
#undef SET
    curl_easy_cleanup(c);
    return ok;
}

/* The official Git branch already supplies signed raw bytes. Do not
 * rewrite, expand identifiers or parse untrusted contents before gpgv. */
static const char root_key[]=KEY;
static const char *keyring=root_key;
#ifdef SMART_RENEWAL
#include "renewal.h"
static bool can_verify(void)
{
    return !access(VERIFY,X_OK) && !access(RENEW,X_OK) && !access("/usr/bin/gpg",X_OK)
           && !access(KEY,R_OK) && !access(KEY ".expires",R_OK);
}
#else
static bool can_verify(void)
{
    char exp[32], *end;
    if (access(CA, R_OK) || access(VERIFY, X_OK) || access(KEY, R_OK) || load(KEY ".expires", exp, 24) <= 0) return false;
    long long t = strtoll(exp, &end, 10);
    return end != exp && !strcmp(end, "\n") && time(NULL) < t;
}

static bool persist_certificate(void) { return true; }
#endif

static bool signature(void)
{
    const char *status = RAM "/.status";
    int fd = open(status, O_RDWR|O_CREAT|O_TRUNC|O_NOFOLLOW|O_CLOEXEC, 0600);
    if (fd < 0) return false;
    unlink(status);
    char *const args[] = {VERIFY, "--homedir", RAM, "--keyring", (char *)keyring, "--status-fd", "1",
                          RAM "/.signature", RAM "/.raw", NULL};
    char buf[8192];
    bool good = !command(args, fd);
    ssize_t n = pread(fd, buf, sizeof buf-1, 0);
    close(fd);
    if (!good || n <= 0 || n >= (ssize_t)sizeof buf-1) return false;
    buf[n]=0;
    const char *first = strstr(buf, "[GNUPG:] VALIDSIG ");
    if (!first || strstr(first+1, "[GNUPG:] VALIDSIG ") ||
        strstr(buf, "[GNUPG:] EXP") || strstr(buf, "[GNUPG:] REV") ||
        strstr(buf, "[GNUPG:] KEYEXPIRED") || strstr(buf, "[GNUPG:] SIGEXPIRED")) return false;
    char fpr[65];
    unsigned hash;
    long long ts, expiry;
    return sscanf(first, "[GNUPG:] VALIDSIG %64s %*s %lld %lld %*u %*u %*u %u", fpr, &ts, &expiry, &hash)==4 &&
        !strcmp(fpr, FINGERPRINT) && ts > 0 && ts <= time(NULL) && (!expiry || expiry > time(NULL)) &&
        (hash == 8 || hash == 9 || hash == 10);
}

struct generation { char id[65]; unsigned rev; long long date; };
struct state { struct generation current, previous; unsigned high; };
static const struct generation builtin = {"builtin", BASE, 0};

static bool valid(const struct generation *g)
{
    if (!strcmp(g->id, "builtin")) return g->rev == BASE && !g->date;
    return strlen(g->id) == 64 && strspn(g->id,"0123456789abcdef") == 64 &&
           g->rev > BASE && g->date > 0;
}

static int format(char text[256], const struct state *s)
{
    const struct generation *c = &s->current, *p = &s->previous;
    return snprintf(text, 256, "1 %s %u %lld %s %u %lld %u\n", c->id, c->rev, c->date,
                    p->id, p->rev, p->date, s->high);
}

static bool read_state(const char *path, struct state *s)
{
    char text[256], check[256];
    struct generation *c = &s->current, *p = &s->previous;
    struct stat st;
    if (lstat(path, &st) && errno == ENOENT) {
        *s = (struct state){builtin, builtin, BASE};
        return true;
    }
    ssize_t n = load(path, text, sizeof text-1);
    return n > 0 && sscanf(text, "1 %64s %9u %12lld %64s %9u %12lld %9u", c->id,
        &c->rev, &c->date, p->id, &p->rev, &p->date, &s->high) == 7 &&
        valid(c) && valid(p) && s->high >= c->rev && s->high >= p->rev &&
        format(check, s) == n && !strcmp(check, text);
}

static bool selected(const struct generation *g)
{
    struct stat st;
    char text[66];
    if (g->rev == BASE) return lstat(RAM "/active", &st) && errno == ENOENT;
    return load(RAM "/active", text, 65) == 65 && !strncmp(g->id,text,64) && text[64]=='\n';
}

static bool select_ram(const struct state *s)
{
    char text[256];
    int n = format(text, s);
    if (!publish(RAM, RAM "/state", text, n)) return false;
    if (s->current.rev == BASE)
        return (!unlink(RAM "/active") || errno == ENOENT) && flush_dir(RAM);
    n = snprintf(text, sizeof text, "%s\n", s->current.id);
    return publish(RAM, RAM "/active", text, n);
}

static int report(const struct state *s)
{
    const struct generation *g = &s->current;
    if (!selected(g)) return fail(3,"state_changed");
    bool current = g->rev != BASE;
    printf("{\"ok\":true,\"available\":%s,\"source\":\"%s\",\"revision\":%u,\"sha256\":",
           can_verify() ? "true" : "false", current ? "updated" : "builtin", g->rev);
    if (current) printf("\"%s\",\"updated_at\":%lld", g->id, g->date);
    else printf("null,\"updated_at\":null");
    printf(",\"rollback\":%s}\n", current ? "true" : "false");
    return 0;
}

static char table[MAX_DB+1], sig[MAX_SIG+1];

static void paths(const char *id, char db[160], char asc[160])
{
    snprintf(db,160, STORE "/%s.h", id);
    snprintf(asc,160, STORE "/%s.asc", id);
}

static bool revision(struct generation *g)
{
    char *version = strstr(table,"\"VERSION: 7.3/");
    unsigned char sha[EVP_MAX_MD_SIZE];
    unsigned n;
    int end;
    if (!version || strstr(version+1,"\"VERSION:") ||
        sscanf(version,"\"VERSION: 7.3/%9u%n", &g->rev, &end) != 1 ||
        (version[end] != ' ' && version[end] != '"') || g->rev <= BASE ||
        !EVP_Digest(table, strlen(table), sha, &n, EVP_sha256(), NULL) || n != 32) return false;
    for (unsigned i=0; i<n; i++) snprintf(g->id+2*i, 3, "%02x",sha[i]);
    return true;
}

/* Return an immutable RAM generation ready for a final active rename. */
static const char *prepare(struct generation *g, bool download)
{
    char path[160], asc[160];
    if (!download && g->rev == BASE) return NULL;
    if (!can_verify()) return "verification_unavailable";
#ifdef SMART_RENEWAL
    if (!choose_key(download)) return "certificate_unavailable";
#endif
    if (download) {
        if (!fetch(URL,table,MAX_DB) || !fetch(URL ".raw.asc",sig,MAX_SIG)) return "download_failed";
    } else {
        paths(g->id,path,asc);
        if (load(path,table,MAX_DB)<1 || load(asc,sig,MAX_SIG)<1) return "generation_missing";
    }
    if (!publish(RAM,RAM "/.raw",table,strlen(table)) ||
        !publish(RAM,RAM "/.signature",sig,strlen(sig))) return "memory_unavailable";
    if (!signature()) return "invalid_signature";
    struct generation v = { .date = time(NULL) };
    if (!revision(&v) || (!download && (v.rev != g->rev || strcmp(v.id,g->id))))
        return "invalid_database";
    if (download) *g = v;
    if (RUN(SMART,"-B",RAM "/.raw","-P","showall") ||
        RUN(SMART,"-B",RAM "/.raw","-P","showall","REVIVAL_CHECK",g->id))
        return "incompatible_database";
    snprintf(path,sizeof path,RAM "/%s.h",g->id);
    if (!publish(RAM,path,table,strlen(table))) return "memory_unavailable";
    if (RUN(SMART,"-B",path,"-P","showall","REVIVAL_REBUILD",g->id)) return "rebuild_failed";
    return NULL;
}

static bool commit(const struct state *s)
{
    char text[256];
    int n = format(text,s);
    return publish(STORE,STORE "/state",text,n);
}

static int transaction(bool restore, bool update)
{
    struct state old, next;
    if (RUN("/usr/sbin/revival-state","require") || !directory(STORE) || !flush_dir(P2))
        return fail(4,"persistent_state_unavailable");
    if (!read_state(STORE "/state",&old)) return fail(3,"invalid_state");
    struct state live = old;
    if (!restore && !selected(&old.current)) {
        if (!read_state(RAM "/state",&live) || !selected(&live.current) ||
            live.high != old.high || (live.current.rev != BASE && strcmp(live.current.id,old.previous.id)))
            return fail(3,"state_changed");
    }
    next = live;
    if (!restore && !update) {
        if (live.current.rev == BASE) return fail(3,"no_previous_database");
        next.current = live.previous;
        next.previous = builtin;
    }
    const char *problem = prepare(&next.current,update);
    if (problem) {
        /* A damaged current generation must never become active. Reverify
         * its predecessor, otherwise fall back to builtin. Preserve p2
         * intact for diagnosis and let a new explicit request repair it. */
        if (restore) {
            next.current = old.previous;
            next.previous = builtin;
            if (prepare(&next.current,false)) next.current = builtin;
            if (!select_ram(&next)) return fail(4,"restore_failed");
        }
        return fail(4,problem);
    }
    if (restore) return select_ram(&old) ? 0 : fail(4,"restore_failed");
    if (update) {
        if (!strcmp(live.current.id,next.current.id))
            return persist_certificate() ? report(&live) : fail(4,"certificate_persistence_failed");
        if (next.current.rev < old.high || next.current.rev <= live.current.rev)
            return fail(3,"older_database");
        next.high = next.current.rev;
        next.previous = live.current;
        if (!persist_certificate()) return fail(4,"certificate_persistence_failed");
        char path[160], asc[160];
        paths(next.current.id,path,asc);
        if (!publish(STORE,path,table,strlen(table)) || !publish(STORE,asc,sig,strlen(sig)))
            return fail(4,"persistence_failed");
    }
    /* One durable pointer for both slots. Boot reconciles a loss of power
     * between this commit and RAM publication. Never run ATA during recovery. */
    if (!commit(&next) || !select_ram(&next)) {
        bool persisted = commit(&old);
        bool restored = select_ram(&live);
        return fail(4,persisted && restored ? "activation_failed" : "recovery_required");
    }
    return report(&next);
}

int main(int argc, char **argv)
{
    umask(077);
    if (geteuid() || argc != 2) return fail(2,"invalid");
    bool status = !strcmp(argv[1],"smart-db"), update = !strcmp(argv[1],"smart-update");
    bool restore = !strcmp(argv[1],"restore");
    if (!status && !update && !restore && strcmp(argv[1],"smart-rollback")) return schedule(argv[1]);
    if (!directory(RAM)) return fail(4,"memory_unavailable");
    int lock = open(RAM,O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
    if (lock < 0 || flock(lock,(status ? LOCK_SH : LOCK_EX)|LOCK_NB)) return fail(3,"busy");
    if (status) {
        struct state s;
        return read_state(RAM "/state",&s) ? report(&s) : fail(3,"invalid_state");
    }
    int rc = transaction(restore,update);
    unlink(RAM "/candidate.asc");
    unlink(RAM "/verified.gpg");
    unlink(RAM "/.raw");
    unlink(RAM "/.signature");
    return rc;
}
