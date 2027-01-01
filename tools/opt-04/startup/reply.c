/* ARM fixture only. No ioctl is forwarded. Only a regular file is admitted. */
#define _GNU_SOURCE
#include <scsi/sg.h>
#include <sys/stat.h>
#include <sys/ioctl.h>
#include <unistd.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
#include <stdio.h>
#include <errno.h>
enum reply_kind { POWER, DATA, STATUS };
#ifdef SMART_DATA
#include "smart-data.h"
#else
static enum reply_kind data_reply(sg_io_hdr_t *io) { (void)io; return POWER; }
#endif
int ioctl(int fd, unsigned long op, ...)
{
    struct stat s;
    if (fstat(fd,&s) || !S_ISREG(s.st_mode) || op!=SG_IO) _exit(119);
    va_list ap; va_start(ap,op);
    sg_io_hdr_t *io=va_arg(ap,sg_io_hdr_t *); va_end(ap);
    enum reply_kind kind=data_reply(io);
    if (kind==DATA) return 0;
    if (kind==POWER) {
        static const unsigned char expected[16]={0x85,6,0x2c,[14]=0xe5};
        if (io->cmd_len!=16 || memcmp(expected,io->cmdp,16) || io->dxfer_len ||
            io->dxfer_direction!=SG_DXFER_NONE || io->mx_sb_len<22) {
            for (int i=0;i<io->cmd_len;i++) fprintf(stderr,"%02x ",io->cmdp[i]);
            _exit(120);
        }
        fprintf(stderr,"SAT16 %u\n",io->timeout);
    }
    unsigned value=atoi(getenv("REPLY"));
    io->status=2; io->masked_status=1; io->driver_status=8;
    io->info=SG_INFO_CHECK; io->sb_len_wr=22;
    unsigned char *b=io->sbp;
    memset(b,0,io->mx_sb_len);
    b[0]=0x72; b[1]=1; b[3]=0x1d; b[7]=14; b[8]=9;
    b[9]=12; b[13]=value; b[21]=0x50;
    if (kind==STATUS) { b[13]=0; b[17]=0x4f; b[19]=0xc2; }
    return 0;
}
