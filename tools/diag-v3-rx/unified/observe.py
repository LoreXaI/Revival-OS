"""Private guest-only event buffer. Never apply to any target or kit."""
from pathlib import Path
import hashlib, sys, shutil

base, root = map(Path,sys.argv[1:])
assert base.name=='guest' and root.name in ("observe", "long_observe") and not root.exists()
assert hashlib.sha256((base/'native').read_bytes()).hexdigest()=='d2a61275bc016df67ca51d699e5b4fc31f1dbc2b2b69f77c2a484829698d25bb'
root.mkdir()
src=shutil.copytree(base/'src', root/'src', symlinks=True)
ra=src/'mm/readahead.c'
code=ra.read_text()
assert hashlib.sha256(code.encode()).hexdigest()=='c5ad7000496173694e7fcc5733acd9ec800ad94b2dc63a71888c7f8f897e0308'
buf=r"""
#include <linux/seq_file.h>
struct obs { u32 k, pid, idx, n, next, begin, good, grants; };
static struct obs events[2048];
static unsigned used;
static int enabled;
void test_nfs_event(u32 k,u32 idx,u32 n);
static void record_event(unsigned k, unsigned idx, unsigned n, unsigned next, unsigned begin, unsigned good, unsigned grants)
{
	unsigned long flags;
	local_irq_save(flags); /* UP guest only, no SMP */
	if (enabled && used < ARRAY_SIZE(events))
		events[used++]=(struct obs){k,current->pid,idx,n,next,begin,good,grants};
	local_irq_restore(flags);
}
void test_nfs_event(u32 k,u32 idx,u32 n)
{
	record_event(k,idx,n,0,0,0,0);
}
EXPORT_SYMBOL_GPL(test_nfs_event);
static int show_obs(struct seq_file *m, void *v)
{
	unsigned i;
	for(i=0;i<used;i++){
		struct obs r=events[i];
		seq_printf(m,"EV %u %u %u %u %u %u %u %u\n",r.k,r.pid,r.idx,r.n,r.next,r.begin,r.good,r.grants);
	}
	return 0;
}
static ssize_t arm_obs(struct file *f,const char __user *p,size_t n,loff_t *o)
{
	enabled=!enabled;
	if (enabled) used=0;
	return n;
}
static int open_obs(struct inode *i,struct file *f){return single_open(f,show_obs,NULL);}
static const struct proc_ops trial_ops={.proc_open=open_obs,.proc_read=seq_read,.proc_write=arm_obs,.proc_release=single_release};
static int __init trial_start(void){
	BUILD_BUG_ON(IS_ENABLED(CONFIG_SMP));
	return proc_create("trial_obs",0600,NULL,&trial_ops)?0:-ENOMEM;
}
late_initcall(trial_start);
"""
def sub(text,a,b):
    if text.count(a)!=1: raise ValueError(a)
    return text.replace(a,b)
if root.name=="long_observe": buf=buf.replace("events[2048]", "events[12288]")
code=sub(code,'enum { V3_GROW512',buf+'\nenum { V3_GROW512')
code=sub(code,'\tv3_hits++;','\tv3_hits++;\n\trecord_event(3,idx,req,v3_next,v3_begin,expected,v3_grants);')
code=sub(code,'\tv3_breaks++;','\trecord_event(4,idx,req,v3_next,v3_begin,expected,v3_grants);\n\t\tv3_breaks++;')
code=sub(code,'\tv3_next = idx + 32;', '\trecord_event(5,idx,req,v3_next,v3_begin,expected,v3_grants);\n\tv3_next = idx + 32;')
code=sub(code,'\t\tmode = V3_GROW512;', '\t\trecord_event(6,idx,req,v3_next,v3_begin,expected,v3_grants);\n\t\tmode = V3_GROW512;')
ra.write_text(code)
nfs=src/'fs/nfsd/nfs3proc.c'
s=nfs.read_text()
s=sub(s,'static __be32\nnfsd3_proc_read(', 'extern void test_nfs_event(u32,u32,u32);\nstatic __be32\nnfsd3_proc_read(')
s=sub(s,'\tresp->status = nfsd_read(rqstp,', '\ttest_nfs_event(1,argp->offset,resp->count);\n\tresp->status = nfsd_read(rqstp,')
s=sub(s,'&resp->count, &resp->eof);', '&resp->count, &resp->eof);\n\ttest_nfs_event(2,argp->offset,resp->count);')
nfs.write_text(s)
