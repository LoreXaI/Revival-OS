// Offline ABI fixture. Two credits, two full READs in reversed completion
// order, then one short final chunk. No SMB server or network involved.
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/types.h>
#include <unistd.h>
typedef uint32_t (*sink_fn)(char *,size_t,void *);
enum { BLOCK=65536, FIN=8192, TOTAL=BLOCK*2+FIN };
uint32_t cli_pull(void *,uint16_t,off_t,off_t,size_t,sink_fn,void *,off_t *);
#ifdef DRIVER
static uint32_t append(char *buf,size_t n,void *arg) {
    return write(*(int *)arg,buf,n)==(ssize_t)n ? 0 : 1;
}
int main(void) {
    FILE *f=fopen(getenv("R4_LOCAL_GET"),"wx");
    assert(f);
    int fd=fileno(f);
    off_t n=0;
    assert(cli_pull(NULL,3,0,TOTAL,2*BLOCK,append,&fd,&n)==0);
    assert(n==TOTAL);
    return fclose(f);
}
#else
static uint32_t chunk[3], balance=2;
static char zeros[BLOCK];
uint32_t smb2cli_conn_max_read_size(void *c) {return BLOCK;}
uint16_t smb2cli_conn_server_encryption_algo(void *c) {return 1;}
uint16_t smb2cli_conn_get_cur_credits(void *c) {return balance;}
bool smb2cli_conn_req_possible(void *c,uint32_t *max) {
    *max=balance*BLOCK;
    return balance>0;
}
void *smb2cli_read_send(void *m,void *e,void *c,uint32_t timeout,void *s,void *t,
        uint32_t n,uint64_t off,uint64_t p,uint64_t v,uint64_t min,uint64_t rem) {
    assert(c==&balance && timeout==123 && p==4 && v==7 && min==8 && rem==2);
    assert(balance && n<=BLOCK && off/BLOCK<3);
    --balance;
    chunk[off/BLOCK]=n;
    return &chunk[off/BLOCK];
}
uint32_t smb2cli_read_recv(void *req,void *m,uint8_t **data,uint32_t *n) {
    *n=*(uint32_t *)req;
    *data=(uint8_t *)zeros;
    return 0;
}
static void *send_one(unsigned i) {
    uint32_t n=i==2?FIN:BLOCK, cap;
    assert(smb2cli_conn_req_possible(&balance,&cap) && cap>=n);
    return smb2cli_read_send(NULL,NULL,&balance,123,NULL,NULL,n,i*BLOCK,4,7,8,2);
}
static void recv_one(void *req) {
    usleep(1000);
    uint8_t *b;
    uint32_t n;
    ++balance;
    assert(smb2cli_read_recv(req,NULL,&b,&n)==0 && n==*(uint32_t *)req && b==(uint8_t *)zeros);
}
uint32_t cli_pull(void *cli,uint16_t fnum,off_t start,off_t size,size_t win,
                  sink_fn sink,void *arg,off_t *got) {
    assert(fnum==3 && !start && size==TOTAL && win==2*BLOCK);
    void *first=send_one(0);
    void *second=send_one(1);
    uint32_t cap;
    assert(!smb2cli_conn_req_possible(&balance,&cap) && !cap);
    recv_one(second);
    recv_one(first);
    for (int i=0;i<2;++i) assert(!sink(zeros,BLOCK,arg));
    recv_one(send_one(2));
    assert(!sink(zeros,FIN,arg));
    *got=TOTAL;
    return 0;
}
#endif
