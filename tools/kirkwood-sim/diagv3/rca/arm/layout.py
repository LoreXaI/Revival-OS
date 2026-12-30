"""Reproduce the guest Symbios driver object, then measure its ARM layout in isolation."""
import hashlib
import json
import os
from pathlib import Path
import shlex
import struct
import subprocess as sp
import sys
import tempfile

SYM=Path('drivers/scsi/sym53c8xx_2')
FIELDS = {
    'reg.dsps':'offsetof(struct sym_reg, nc_dsps)',
    'reg.sdid':'offsetof(struct sym_reg, nc_sdid)',
    'reg.dsa':'offsetof(struct sym_reg, nc_dsa)',
    'ccb.ssss_status':'offsetof(struct sym_ccb, ssss_status)',
    'ccb.host_flags':'offsetof(struct sym_ccb, host_flags)',
    'ccb.sv_scsi_status':'offsetof(struct sym_ccb, sv_scsi_status)',
    'ccb.sv_xerr_status':'offsetof(struct sym_ccb, sv_xerr_status)',
    'SIR_BAD_SCSI_STATUS':'SIR_BAD_SCSI_STATUS',
    'S_CHECK_COND':'S_CHECK_COND',
    'S_TERMINATED':'S_TERMINATED',
    'HF_SENSE':'HF_SENSE',
    'size.sym_hcb':'sizeof(struct sym_hcb)',
    'size.sym_tcb':'sizeof(struct sym_tcb)',
    'size.sym_tcbh':'sizeof(struct sym_tcbh)',
    'size.sym_ccb':'sizeof(struct sym_ccb)',
    'size.scsi_target':'sizeof(struct scsi_target)',
    'size.spi_transport_attrs':'sizeof(struct spi_transport_attrs)',
    'size.cluster':'SYM_MEM_CLUSTER_SIZE',
    'page_offset':'PAGE_OFFSET',
    'hcb.target':'offsetof(struct sym_hcb, target)',
    'hcb.target2':'offsetof(struct sym_hcb, target[2])',
    'hcb.target2.starget':'offsetof(struct sym_hcb, target[2].starget)',
    'hcb.target2.tgoal':'offsetof(struct sym_hcb, target[2].tgoal)',
    'hcb.target2.lun0_sa':'offsetof(struct sym_hcb, target[2].head.lun0_sa)',
    'hcb.target2.luntbl_sa':'offsetof(struct sym_hcb, target[2].head.luntbl_sa)',
    'hcb.target3':'offsetof(struct sym_hcb, target[3])',
    'hcb.hcb_ba':'offsetof(struct sym_hcb, hcb_ba)',
    'hcb.targtbl':'offsetof(struct sym_hcb, targtbl)',
    'hcb.targtbl_ba':'offsetof(struct sym_hcb, targtbl_ba)',
    'tcb.starget':'offsetof(struct sym_tcb, starget)',
    'tcb.tgoal':'offsetof(struct sym_tcb, tgoal)',
    'ccb.target':'offsetof(struct sym_ccb, target)',
    'ccb.lun':'offsetof(struct sym_ccb, lun)',
    'ccb.nego_status':'offsetof(struct sym_ccb, nego_status)',
    'ccb.scsi_smsg2':'offsetof(struct sym_ccb, scsi_smsg2)',
    'ccb.sensecmd':'offsetof(struct sym_ccb, sensecmd)',
    'ccb.sns_bbuf':'offsetof(struct sym_ccb, sns_bbuf)',
    'ccb.sv_resid':'offsetof(struct sym_ccb, sv_resid)',
    'ccb.ccb_ba':'offsetof(struct sym_ccb, ccb_ba)',
    'starget.data':'offsetof(struct scsi_target, starget_data)',
}

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(root):
    obj=root/'grr/obj'
    src=root/'guest/src'
    cmdfile=obj/SYM/'.sym_hipd.o.cmd'
    args=shlex.split(cmdfile.read_text().splitlines()[0].split(' := ',1)[1])
    ref=obj/SYM/'sym_hipd.o'
    if sha(ref)!=sha(root/'guest/obj'/SYM/'sym_hipd.o'):
        raise ValueError('driver objects differ')
    if not (args[-3]=='-o' and args[-2]==str(SYM/'sym_hipd.o') and
            args[-1]==str(root/'grr/src'/SYM/'sym_hipd.c')):
        raise ValueError('Kbuild flags')
    cross=args[0].removesuffix('gcc')
    args=[a.replace(str(root/'grr/src/'),str(src)) for a in args[:-3] if not a.startswith('-Wp,-MMD,')]
    source=src/SYM/'sym_hipd.c'
    with tempfile.TemporaryDirectory(dir='/dev/shm') as tmp:
        tmp=Path(tmp)
        local=tmp/'sym_hipd.o'
        env=dict(os.environ,TMPDIR=str(tmp),LC_ALL='C')
        for d in ('include','arch','drivers'):
            (tmp/d).symlink_to(obj/d,target_is_directory=True)
        sp.run(args+['-o',local,source],cwd=tmp,env=env,check=True)
        if sha(local)!=sha(ref):
            raise ValueError('driver replay mismatch '+sha(local))
        clone=tmp/'sym_hipd.c'
        clone.write_text(source.read_text()+'\nconst u32 layout[] __section(".layout") = {\n'+
                         ',\n'.join(FIELDS.values())+'\n};\n'+
                         'const struct spi_transport_attrs wide __section(".wide") = {.support_wide=1};\n')
        sp.run(args+['-o',tmp/'layout.o',clone.name],cwd=tmp,env=env,check=True)
        for name in ('layout','wide'):
            sp.run([cross+'objcopy','-O','binary','-j','.'+name,'layout.o',name],cwd=tmp,env=env,check=True)
        values=struct.unpack('<'+'I'*len(FIELDS),(tmp/'layout').read_bytes())
        out=dict(zip(FIELDS,values))
        pos,=[i for i,b in enumerate((tmp/'wide').read_bytes()) if b]
        out.update(wide_byte=pos,wide_mask=(tmp/'wide').read_bytes()[pos],
                   wide_from_starget=out['starget.data']+pos)
        return dict(layout_bytes=out,sha256=dict(compiler=sha(Path(args[0])),object=sha(ref),
                                                reproduced=sha(local),source=sha(source),
                                                measured_object=sha(tmp/'layout.o')))
if __name__=='__main__':
    print(json.dumps(run(Path(sys.argv[1])),indent=2,sort_keys=True))
