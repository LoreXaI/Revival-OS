// Dedicated single-threaded, single-GET Samba 4.23.6 amd64 lab client only.
// The opaque types and 32-bit NTSTATUS follow the installed x86-64 ABI.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

typedef uint32_t status;
typedef status (*sink_fn)(char *,size_t,void *);
typedef unsigned long long U;
static int log_fd = -1;
static const char *path;
static uint16_t (*credits)(void *);
static uint32_t (*max_read)(void *);
static uint16_t (*cipher)(void *);
static bool (*possible)(void *,uint32_t *);
static void *(*submit)(void *,void *,void *,uint32_t,void *,void *,uint32_t,
                       uint64_t,uint64_t,uint64_t,uint64_t,uint64_t);
static status (*complete)(void *,void *,uint8_t **,uint32_t *);
static status (*pull)(void *,uint16_t,off_t,off_t,size_t,sink_fn,void *,off_t *);
static struct request {
    void *req, *conn;
    U id, off;
    uint32_t len;
} active[256];
static U counter;
struct delivery {
    sink_fn sink;
    void *arg;
    off_t pos;
};
static struct delivery *current;

static U now(void) {
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC,&t)) _exit(125);
    return (U)t.tv_sec*1000000000+t.tv_nsec;
}
static void emit(const char *data, size_t n) {
    ssize_t rc;
    do { rc=write(log_fd,data,n); } while (rc<0 && errno==EINTR);
    if (rc!=(ssize_t)n) _exit(125); // invalidate run rather than lose data
}
static void event(U start, U end, const char *kind, U id, U off, U len,
                  long long actual, int before, int after, status st, void *conn) {
    int e=errno;
    char row[320];
    struct stat s;
    long long size=stat(path,&s)==0 ? s.st_size : -1;
    U sampled=now();
    int n=snprintf(row,sizeof row,
        "%llu,%llu,%s,%llu,%llu,%llu,%lld,%d,%d,%u,%llu,%lld,%u,%u\n",
        start,end,kind,id,off,len,actual,before,after,st,sampled,size,
        conn?max_read(conn):0,conn?cipher(conn):0);
    if (n<0 || (size_t)n>=sizeof row) _exit(125);
    emit(row,(size_t)n);
    errno=e;
}
__attribute__((constructor))
static void init(void) {
    const char *out=getenv("R4_TIMELINE");
    path=getenv("R4_LOCAL_GET");
    if (!out || !path) _exit(125);
    unsetenv("LD_PRELOAD");
    log_fd=open(out,O_WRONLY|O_CREAT|O_EXCL|O_CLOEXEC|O_NOFOLLOW,0600);
    if (log_fd<0) _exit(125);
#define LOAD(p,s) if (!(p=dlsym(RTLD_NEXT,#s))) _exit(125)
    LOAD(credits,smb2cli_conn_get_cur_credits);
    LOAD(max_read,smb2cli_conn_max_read_size);
    LOAD(cipher,smb2cli_conn_server_encryption_algo);
    LOAD(possible,smb2cli_conn_req_possible);
    LOAD(submit,smb2cli_read_send);
    LOAD(complete,smb2cli_read_recv);
    LOAD(pull,cli_pull);
    static const char header[]=
        "start_ns,end_ns,event,seq,offset,length,result,credit_pre,credit_post,status,stat_ns,file_bytes,max_read,cipher_id\n";
    emit(header,sizeof header-1);
}
bool smb2cli_conn_req_possible(void *conn,uint32_t *max) {
    if (!current) return possible(conn,max);
    int before=credits(conn);
    U t=now();
    bool ok=possible(conn,max);
    event(t,now(),ok?"eligible":"blocked",0,0,max?*max:0,-1,before,credits(conn),0,conn);
    return ok;
}
void *smb2cli_read_send(void *mem,void *ev,void *conn,uint32_t timeout,
        void *session,void *tcon,uint32_t len,uint64_t off,uint64_t persistent,
        uint64_t vol,uint64_t min,uint64_t remaining) {
    int before=credits(conn);
    U t=now();
    void *req=submit(mem,ev,conn,timeout,session,tcon,len,off,persistent,vol,min,remaining);
    U end=now(), id=++counter;
    if (req) {
        size_t k=0;
        while (k<256 && active[k].req) k++;
        if (k==256) _exit(125);
        active[k]=(struct request){req,conn,id,off,len};
    }
    event(t,end,req?"submit":"null_req",id,off,len,-1,before,credits(conn),0,conn);
    return req;
}
status smb2cli_read_recv(void *req,void *mem,uint8_t **data,uint32_t *len) {
    size_t k=0;
    while (k<256 && active[k].req!=req) k++;
    if (k==256) _exit(125);
    struct request *r=&active[k];
    int before=credits(r->conn);
    U t=now();
    status st=complete(req,mem,data,len);
    event(t,now(),st==0x103?"pending":"recv",r->id,r->off,r->len,
          *len,before,credits(r->conn),st,r->conn);
    if (st!=0x103) r->req=NULL;
    return st;
}
static status deliver(char *buf,size_t n,void *arg) {
    struct delivery *d=arg;
    U t=now();
    status st=d->sink(buf,n,d->arg);
    event(t,now(),"sink",0,d->pos,n,st?-1:(long long)n,-1,-1,st,NULL);
    if (!st) d->pos+=n;
    return st;
}
status cli_pull(void *cli,uint16_t fnum,off_t start,off_t size,size_t window,
                sink_fn sink,void *priv,off_t *received) {
    struct delivery d={sink,priv,start};
    if (current) _exit(125);
    current=&d;
    U t=now();
    event(t,t,"begin",0,start,size,window,-1,-1,0,NULL);
    status st=pull(cli,fnum,start,size,window,deliver,&d,received);
    t=now();
    event(t,t,"end",0,start,size,st?-1:*received,-1,-1,st,NULL);
    current=NULL;
    return st;
}
