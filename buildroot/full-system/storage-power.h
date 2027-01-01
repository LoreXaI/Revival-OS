/* SPDX-License-Identifier: GPL-3.0-or-later */
#ifndef REVIVAL_STORAGE_POWER_H
#define REVIVAL_STORAGE_POWER_H
#include <linux/hdreg.h>
#include <scsi/sg.h>
#include <sys/ioctl.h>

/* CHECK POWER MODE only. The caller owns the verified fd, deadline,
 * runtime PM and wake policy. No data transfer or second attempt.
 * The wire values follow smartmontools 7.4 ataPrintMain. An error is
 * not evidence of sleep. In particular UNKNOWN must not alias zero. */
enum storage_mode {
    DISK_UNKNOWN=-1, DISK_STANDBY=0, DISK_STANDBY_Y=1,
    DISK_ACTIVE_NV_DOWN=0x40, DISK_ACTIVE_NV_UP=0x41,
    DISK_IDLE=0x80, DISK_IDLE_A=0x81, DISK_IDLE_B=0x82,
    DISK_IDLE_C=0x83, DISK_ACTIVE_OR_IDLE=0xff
};
static inline enum storage_mode storage_taskfile(unsigned char status,
                                                unsigned char error,
                                                unsigned char count)
{
    if ((status&0xe9)!=0x40 || error) return DISK_UNKNOWN;
    switch (count) {
    case DISK_STANDBY: case DISK_STANDBY_Y:
    case DISK_ACTIVE_NV_DOWN: case DISK_ACTIVE_NV_UP:
    case DISK_IDLE: case DISK_IDLE_A: case DISK_IDLE_B: case DISK_IDLE_C:
    case DISK_ACTIVE_OR_IDLE: return (enum storage_mode)count;
    default: return DISK_UNKNOWN;
    }
}

/* H3 libata CK_COND with exactly one ATA return descriptor. Padding
 * outside its declared length is immaterial. Never infer missing registers. */
static inline enum storage_mode storage_sat_result(const sg_io_hdr_t *io)
{
    const unsigned char *s=io->sbp;
    if (!s || io->status!=2 || io->masked_status!=1 || io->msg_status ||
        io->host_status || io->driver_status!=8 || io->info!=SG_INFO_CHECK ||
        io->resid || io->sb_len_wr<22 || io->sb_len_wr>io->mx_sb_len ||
        s[0]!=0x72 || s[1]!=1 || s[2] || s[3]!=0x1d || s[7]!=14 ||
        s[8]!=9 || s[9]!=12 || s[10]) return DISK_UNKNOWN;
    return storage_taskfile(s[21],s[11],s[13]);
}

enum storage_transport { STORAGE_HDIO, STORAGE_SAT16 };
static inline enum storage_mode storage_check_power(int fd,enum storage_transport via)
{
    if (via==STORAGE_HDIO) {
        unsigned char args[4]={WIN_CHECKPOWERMODE1,0,0,0};
        if (ioctl(fd,HDIO_DRIVE_CMD,args)) return DISK_UNKNOWN;
        return storage_taskfile(args[0],args[1],args[2]);
    }
    if (via!=STORAGE_SAT16) return DISK_UNKNOWN;
    /* Same no-data CDB and command timeout as smartctl -d sat,16.
     * A shorter administrative deadline requires an isolated caller. */
    unsigned char cdb[16]={0x85,0x06,0x2c,[14]=WIN_CHECKPOWERMODE1}, sense[64]={0};
    sg_io_hdr_t io={.interface_id='S',.dxfer_direction=SG_DXFER_NONE,
        .cmd_len=sizeof(cdb),.cmdp=cdb,.mx_sb_len=sizeof(sense),.sbp=sense,.timeout=60000};
    if (ioctl(fd,SG_IO,&io)) return DISK_UNKNOWN;
    return storage_sat_result(&io);
}
#endif
