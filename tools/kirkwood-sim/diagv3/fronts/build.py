"""Observer for a disposable UP guest only, never linked to target kernels."""
from pathlib import Path
from types import SimpleNamespace
import subprocess as sp
import sys
import os
import json

HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE))
import sibling as s

def sub(text,a,b):
    s.check(text.count(a)==1,a)
    return text.replace(a,b)

def build(base,root):
    os.umask(0o077)
    args=SimpleNamespace(kind="guest",patch=HERE/"ra/ra.patch",rr=True)
    s.stage(args,base,root)
    src, obj = root/"src",root/"obj"
    file=src/"drivers/md/raid1.c"
    s.check(not file.is_symlink() and file.stat().st_nlink==1 and
            s.digest(file)=="bd6052a0c627fc7e290baddbfcca8cac64d2e9bc4a7ad6e972d994b88048710a","RR")
    source=file.read_text()
    anchor="static void raid1_end_read_request(struct bio *bio)"
    source=sub(source,anchor,(HERE/"fronts/watch.inc").read_text()+"\n"+anchor)
    anchor="\tupdate_head_pos(r1_bio->read_disk, r1_bio);\n\n\tif (uptodate) {"
    source=sub(source,anchor,"\tfront_md(3, r1_bio, r1_bio->read_disk, !uptodate);\n"+anchor)
    anchor="\tsubmit_bio_noacct(read_bio);"
    source=sub(source,anchor,"\tfront_md(2, r1_bio, rdisk, 0);\n"+anchor)
    source=sub(source,'\tunsigned int kb;\n\tint disk;\n','\tunsigned int kb;\n\tint disk;\n\tu32 why = 4;\n')
    source=sub(source,'choose_best_rdev(struct r1conf *conf, struct r1bio *r1_bio)',
               'choose_best_rdev(struct r1conf *conf, struct r1bio *r1_bio, u32 *why)')
    source=sub(source,'if (!should_choose_next(conf, disk))\n\t\t\t\treturn disk;',
               'if (!should_choose_next(conf, disk)) {\n\t\t\t\t*why = 1;\n\t\t\t\treturn disk;\n\t\t\t}')
    source=sub(source,'|| ctl.min_pending == 0))\n\t\treturn ctl.min_pending_disk;\n\telse\n\t\treturn ctl.closest_dist_disk;',
               '|| ctl.min_pending == 0)) {\n\t\t*why = 2;\n\t\treturn ctl.min_pending_disk;\n\t}\n\t*why = 3;\n\treturn ctl.closest_dist_disk;')
    source=sub(source,'disk = choose_best_rdev(conf, r1_bio);',
               'disk = choose_best_rdev(conf, r1_bio, &why);\n\tfront_md(1, r1_bio, disk, why);')
    source=sub(source,'\treturn register_md_personality(&raid1_personality);',
               '\tif (!proc_create("rrfront", 0600, NULL, &front_ops))\n\t\treturn -ENOMEM;\n\treturn register_md_personality(&raid1_personality);')
    file.write_text(source)
    sc=src/'drivers/scsi'
    orig=sc.resolve()
    sc.unlink()
    sc.mkdir()
    for entry in orig.iterdir():
        if entry.name!='scsi_lib.c':
            (sc/entry.name).symlink_to(entry)
    spi=sc/'scsi_lib.c'
    text=(orig/spi.name).read_text()
    anchor="static int scsi_dispatch_cmd(struct scsi_cmnd *cmd)"
    text=sub(text,anchor,'extern void front_scsi(u32 kind, struct request *req, u32 result);\n'+anchor)
    for n,fun,val in [(4,'start(cmd)','0'),(5,'done(cmd)','cmd->result'),(6,'error(cmd, rtn)','rtn')]:
        tag='\ttrace_scsi_dispatch_cmd_'+fun+';'
        text=sub(text,tag,tag+'\n\tfront_scsi('+str(n)+', scsi_cmd_to_rq(cmd), '+val+');')
    spi.write_text(text)
    sp.run(["make","-s","-C",src,"O="+str(obj),"-j2","zImage"],check=True)
    s.check(s.digest(base/'guest/obj/.config')==s.digest(obj/'.config'),'config')
    record=dict(config=s.digest(obj/'.config'),raid1=s.digest(file),scsi=s.digest(spi),
                ra=s.digest(src/"mm/readahead.c"),vmlinux=s.digest(obj/"vmlinux"),
                kernel=s.digest(obj/"arch/arm/boot/zImage"))
    (root/"build.json").write_text(json.dumps(record,indent=2,sort_keys=True)+"\n")

if __name__=="__main__":
    build(Path(sys.argv[1]).absolute(),Path(sys.argv[2]).absolute())
