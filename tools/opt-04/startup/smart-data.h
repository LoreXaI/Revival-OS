/* Run only with the synthetic regular file in parity.py's isolated root.
 * Return a minimal SMART-capable disk with one temperature attribute. */
static int data_reply(sg_io_hdr_t *io)
{
    const unsigned char *c=io->cmdp;
    if (io->cmd_len!=16 || c[0]!=0x85 || io->mx_sb_len<22) _exit(121);
    for (unsigned i=0;i<16;i++) fprintf(stderr,"%02x",c[i]);
    fprintf(stderr," %u %u\n", io->dxfer_len,io->timeout);
    if (c[14]==0xe5) return 0;
    if (c[14]==0xb0 && c[4]==0xda && !io->dxfer_len) {
        unsigned char *b=taskfile(io);
        b[17]=0x4f; b[19]=0xc2;
        return 1;
    }
    if (!io->dxferp || io->dxfer_direction!=SG_DXFER_FROM_DEV || io->dxfer_len!=512) _exit(122);
    unsigned char *p=io->dxferp;
    memset(p,0,512);
    if (c[14]==0xec) {
        p[0]=0x40; p[164]=1; p[167]=0x40; p[170]=1; p[175]=0x40;
        p[510]=0xa5;
    } else if (c[14]==0xb0 && c[4]==0xd0) {
        p[0]=1; p[2]=194; p[3]=0x22; p[5]=p[6]=105;
        p[7]=atoi(getenv("TEMP")); p[363]=0xf7; p[367]=0x10;
    } else if (c[14]==0xb0 && c[4]==0xd1) {
        p[0]=1; p[2]=194;
    } else _exit(123);
    for (unsigned i=0;i<511;i++) p[511]-=p[i];
    return 1;
}
