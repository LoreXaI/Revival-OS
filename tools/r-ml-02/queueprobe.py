"""Separate diagnostic build of the synthetic 100 Hz guest."""
from pathlib import Path
import runpy
edit=runpy.run_path(str(Path(__file__).with_name("dispatch.py")))["edit"]
sc="drivers/scsi/scsi_lib.c"
blk="block/blk-mq.c"
sched="block/blk-mq-sched.c"
def mark(k,v):
    return "{ extern void worker08(unsigned int, unsigned int); worker08(%d, %s); }"%(k,v)
def after(f,a,k,v):edit(f,a,a+"\n\t"+mark(k,v))
def wrap(f,a,k,v):edit(f,a,"{ "+mark(k,v)+" "+a+" }")
# LSI return, scsi_dispatch_cmd result (also early busy), failed budget.
after(sc,"rtn = host->hostt->queuecommand(host, cmd);",85,"rtn")
after(sc,"reason = scsi_dispatch_cmd(cmd);",86,"reason")
after(sc,"if (token >= 0)\n\t\treturn token;",87,"q->id")
wrap(sc,"blk_mq_delay_run_hw_queues(sdev->request_queue, SCSI_QUEUE_DELAY);",88,"jiffies")
key="((hctx->queue->id & 0xffff) << 16) | ((hctx->queue_num & 255) << 8)"
s="kblockd_mod_delayed_work_on(blk_mq_hctx_next_cpu(hctx), &hctx->run_work,"
edit(blk,s,mark(89,key+" | (msecs & 63) | (timer_pending(&hctx->run_work.timer) ? 64 : 0) | (delayed_work_pending(&hctx->run_work) ? 128 : 0)")+"\n\t"+s)
after(blk,"container_of(work, struct blk_mq_hw_ctx, run_work.work);",90,key)
after(blk,"trace_block_rq_requeue(rq);",91,"q->id")
wrap(blk,"blk_mq_delay_run_hw_queue(hctx, BLK_MQ_RESOURCE_DELAY);",92,"jiffies")
delay="blk_mq_delay_run_hw_queues(q, BLK_MQ_BUDGET_DELAY);"
edit(sched,"if (run_queue)\n\t\t\t"+delay,"if (run_queue) { "+mark(93,"jiffies")+" "+delay+" }")
edit(sched,delay+"\n\t\t\tbreak;",mark(94,"jiffies")+" "+delay+"\n\t\t\tbreak;")
for name,k in (("trace_scsi_dispatch_cmd_start(cmd);",95),("trace_scsi_dispatch_cmd_done(cmd);",96)):
    edit(sc,name,"if (cmd->cmnd[0] != READ_10) "+mark(k,"(cmd->device->id << 8) | cmd->cmnd[0]")+"\n\t"+name)
after("drivers/md/md.c","/* time to update curr_resync_completed */",97,"j")
edit("drivers/md/md.c","mddev->curr_resync_completed = j;\n\t\t\tif (test_bit(MD_RECOVERY_SYNC","mddev->curr_resync_completed = j;\n\t\t\tlog08(98,j);\n\t\t\tif (test_bit(MD_RECOVERY_SYNC")
after("kernel/time/tick-common.c","do_timer(1);",99,"jiffies")
after(sc,"out_put_budget:\n\tscsi_mq_put_budget(q, cmd->budget_token);",100,"ret")
