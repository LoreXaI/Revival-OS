/* Run only with the synthetic regular file in parity.py's isolated root.
 * Return a minimal SMART-capable disk with one temperature attribute. */
static enum reply_kind data_reply(sg_io_hdr_t *io)
{
    const unsigned char *c=io->cmdp;
    if (io->cmd_len!=16 || c[0]!=0x85 || io->mx_sb_len<22) _exit(121);
    for (unsigned i=0;i<16;i++) fprintf(stderr,"%02x",c[i]);
    fprintf(stderr," %u %u\n", io->dxfer_len,io->timeout);
    if (c[14]==0xe5) return POWER;
    if (c[14]==0xb0 && c[4]==0xda && !io->dxfer_len) return STATUS;
    if (!io->dxferp || io->dxfer_direction!=SG_DXFER_FROM_DEV || io->dxfer_len!=512) _exit(122);
    unsigned char *p=io->dxferp;
    memset(p,0,512);
    if (c[14]==0xec) {
        p[0]=0x40; p[164]=1; p[167]=0x40; p[170]=1; p[175]=0x40;
        p[510]=0xa5;
    } else if (c[14]==0xb0 && c[4]==0xd0) {
        p[0]=1; p[2]=194; p[3]=0x22; p[5]=p[6]=105;
        p[7]=atoi(getenv("TEMP")); p[363]=0xf7; p[367]=0x10; p[370]=1;
    } else if (c[14]==0xb0 && c[4]==0xd1) {
        p[0]=1; p[2]=194;
    } else if (c[14]==0xb0 && c[4]==0xd5 && (c[8]==1 || c[8]==6)) {
        p[0]=1;
    } else _exit(123);
    for (unsigned i=0;i<511;i++) p[511]-=p[i];
    return DATA;
}
