"""Diagnostic only, one synchronous read at a time on synthetic md0, never export pointers."""
from pathlib import Path
import runpy
runpy.run_path(str(Path(__file__).with_name("workers.py")))
def edit(file,old,new):
    p=Path(file)
    s=p.read_text()
    if s.count(old)!=1:
        raise ValueError(old)
    p.write_text(s.replace(old,new))
edit("drivers/md/md.c",'log08(70, !strcmp','log08(70, is_idle_task(p) ? 4 : !strcmp')
edit("drivers/md/raid1.c",'submit_bio_noacct(read_bio);','''{
        extern void worker08(unsigned int, unsigned int);
        worker08(80, (MINOR(bio_dev(read_bio)) << 24) | (unsigned int)(read_bio->bi_iter.bi_sector + get_start_sect(read_bio->bi_bdev)));
    }
    submit_bio_noacct(read_bio);''')
def rq(k,v):
    return '''{
        struct request *q08 = '''+v+''';
        extern void worker08(unsigned int, unsigned int);
        if (req_op(q08) == REQ_OP_READ && q08->part)
            worker08('''+str(k)+''', (MINOR(q08->part->bd_dev) << 24) | (unsigned int)blk_rq_pos(q08));
    }'''
for f,o,k,v in (("block/blk-mq.c","trace_block_rq_issue(rq);",81,"rq"),
        ("drivers/scsi/scsi_lib.c","trace_scsi_dispatch_cmd_start(cmd);",82,"scsi_cmd_to_rq(cmd)"),
        ("drivers/scsi/scsi_lib.c","trace_scsi_dispatch_cmd_done(cmd);",83,"req"),
        ("block/blk-mq.c","trace_block_rq_complete(req, error, nr_bytes);",84,"req")):
    edit(f,o,rq(k,v)+"\n\t"+o)
