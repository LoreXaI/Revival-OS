/* Sequential harness only. Time ticks, device and sysfs are synthetic. */
#include <errno.h>
#define DEFINE_SPINLOCK(x) int x
#define spin_lock_bh(p) assert(!(*(p))++)
#define spin_unlock_bh(p) assert((*(p))-- == 1)
#ifndef WRITE_ONCE
#define WRITE_ONCE(x,y) ((x)=(y))
#endif
#ifndef ARRAY_SIZE
#define ARRAY_SIZE(x) (sizeof(x)/sizeof(x[0]))
#endif
#define module_param_named(...)
#define module_param_cb(...)
#define PAGE_SIZE 4096
#define scnprintf snprintf
#define kstrtouint(v,b,s) (sscanf(v,"%u",s)==1 ? 0 : -EINVAL)
struct kernel_param;
struct kernel_param_ops {
    int (*set)(const char *,const struct kernel_param *);
    int (*get)(char *,const struct kernel_param *);
};
static u64 ticks;
static u64 ktime_get_ns(void) { return ++ticks; }
static char fake_base[4096];
#define writel(v,a) do { assert((a)==fake_base+INT_MASK); wr(INT_MASK,v); } while (0)
