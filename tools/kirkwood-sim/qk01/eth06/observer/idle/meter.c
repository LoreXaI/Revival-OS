// SPDX-License-Identifier: GPL-2.0-only
/* QK-01 single CPU guest, synthetic inputs only. No path or command arguments logged. */
#include <linux/module.h>
#include <linux/tracepoint.h>
#include <linux/proc_fs.h>
#include <linux/binfmts.h>
#include <linux/vmalloc.h>
#include <linux/sched.h>
#include <linux/sched/clock.h>
#include <linux/sched/signal.h>
#include <linux/timekeeping.h>
#include <linux/fs.h>

#define CAP 350000
struct event {
    u64 ns, value;
    u32 pid, type;
    char name[24];
};
static struct event *events;
static unsigned int used;
static bool running, overflow;
static void record(char type, struct task_struct *p, u64 value, const char *name)
{
    unsigned long flags;
    struct event *e;
    local_irq_save(flags);
    if (!running)
        goto done;
    if (used == CAP) {
        overflow = true;
        goto done;
    }
    e = events + used++;
    e->ns = ktime_get_ns();
    e->value = value;
    e->pid = p->pid;
    e->type = type;
    if (name)
        strscpy(e->name, name, sizeof(e->name));
done:
    local_irq_restore(flags);
}
static void born(void *x, struct task_struct *p, struct task_struct *c)
{
    record(c->tgid == c->pid ? 'F' : 'T', c, p->pid, p->comm);
}
static void image(void *x, struct task_struct *p, pid_t old, struct linux_binprm *b)
{
    record('E', p, old, kbasename(b->filename));
}
static void wake(void *x, struct task_struct *p)
{
    record('W', p, current->pid, NULL);
}
static void switched(void *x, bool preempt, struct task_struct *p,
                     struct task_struct *n, unsigned int state)
{
    if (p->pid)
        record('S', p, p->se.sum_exec_runtime, p->comm);
}
static void exited(void *x, struct task_struct *p)
{
    record('X', p, p->exit_code, p->comm);
}
static struct probe { const char *name; void *fn; struct tracepoint *tp; } probes[] = {
    {"sched_process_fork", born}, {"sched_process_exec", image}, {"sched_wakeup", wake},
    {"sched_switch", switched}, {"sched_process_exit", exited}
};
static void locate(struct tracepoint *tp, void *unused)
{
    unsigned i;
    for (i=0; i<ARRAY_SIZE(probes); i++)
        if (!strcmp(tp->name, probes[i].name))
            probes[i].tp = tp;
}
static ssize_t dump(struct file *f, char __user *buf, size_t count, loff_t *offset)
{
    WRITE_ONCE(running, false);
    if (overflow)
        return -ENOSPC;
    return simple_read_from_buffer(buf, count, offset, events, used * sizeof(*events));
}
static const struct proc_ops ops = { .proc_read=dump };
static int __init start(void)
{
    int i, err=-ENOENT;
    if (num_possible_cpus()!=1 || sizeof(struct event)!=48)
        return -EINVAL;
    events=vzalloc(array_size(CAP,sizeof(*events)));
    if (!events)
        return -ENOMEM;
    for_each_kernel_tracepoint(locate, NULL);
    for (i=0; i<ARRAY_SIZE(probes); i++) {
        if (!probes[i].tp) {
            err=-ENOENT;
            goto bad;
        }
        err=tracepoint_probe_register(probes[i].tp, probes[i].fn, NULL);
        if (err)
            goto bad;
    }
    if (!proc_create("qk_idle", 0400, NULL, &ops)) {
        err=-ENOMEM;
        goto bad;
    }
    running=true;
    return 0;
bad:
    while (i-- > 0)
        tracepoint_probe_unregister(probes[i].tp, probes[i].fn, NULL);
    tracepoint_synchronize_unregister();
    vfree(events);
    return err;
}
module_init(start);
MODULE_LICENSE("GPL");
