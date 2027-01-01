/* Experimental parser, only for the verified synthetic attribute layout.
 * No disk lookup, no retry. Caller owns identity, active PM and time limits. */
struct reading {
    unsigned temp, status, remaining_tenths, short_min, extended_min, offline, flags, caps;
};
static bool decode_data(const unsigned char *p,struct reading *out)
{
    unsigned char sum=0;
    for (unsigned i=0;i<512;i++) sum+=p[i];
    if (sum || p[0]!=1 || p[1] || !(p[367]&0x10) ||
        p[363]<0xf0 || p[363]>0xf9) return false;
    unsigned t=0;
    for (unsigned i=2;i<362;i+=12) {
        if (p[i]!=194) continue;
        if (t || !p[i+5] || p[i+5]>99 || p[i+6]) return false;
        t=p[i+5];
    }
    unsigned m=p[373]==255 ? p[375]+256U*p[376] : p[373];
    if (!t || !m || (p[373]==255 && m<255)) return false;
    *out=(struct reading){t,p[363],p[363]&15,p[372],m,p[362],p[367],p[368]+256U*p[369]};
    return true;
}
static bool read_data(int fd,struct reading *out)
{
    unsigned char p[512]={0}, sense[64]={0};
    unsigned char cdb[16]={0x85,8,14,[4]=0xd0,[6]=1,[10]=0x4f,[12]=0xc2,[14]=0xb0};
    sg_io_hdr_t io={.interface_id='S',.dxfer_direction=SG_DXFER_FROM_DEV,
        .cmd_len=sizeof(cdb),.cmdp=cdb,.mx_sb_len=sizeof(sense),.sbp=sense,
        .dxfer_len=sizeof(p),.dxferp=p,.timeout=60000};
    return !ioctl(fd,SG_IO,&io) && !io.status && !io.masked_status && !io.msg_status &&
        !io.host_status && !io.driver_status && !io.info && !io.resid && !io.sb_len_wr &&
        decode_data(p,out);
}
