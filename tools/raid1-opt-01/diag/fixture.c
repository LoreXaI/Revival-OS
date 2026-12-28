// SPDX-License-Identifier: GPL-2.0-or-later
/* Serial state-machine replay. No claim about scheduler or lock behaviour. */
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/types.h>

typedef uint64_t u64;
typedef uint32_t u32;
#define __user
#define noinline __attribute__((noinline))
#define CAP_SYS_ADMIN 1
#define HZ 100
#define U32_MAX UINT32_MAX
#define PAGE_SIZE 4096
#define RESYNC_SECTORS 128
#define MD_RECOVERY_CHECK 0
#define NSEC_PER_SEC 1000000000ULL
#define NSEC_PER_MSEC 1000000ULL
#define DIV_ROUND_UP(n,d) (((n)+(d)-1)/(d))
#define min(x,y) ((x)<(y)?(x):(y))
#define max(x,y) ((x)>(y)?(x):(y))
#define ARRAY_SIZE(x) (sizeof(x)/sizeof(*(x)))
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x,y) ((x)=(y))
#define test_bit(bit,x) (*(x)&(1UL<<(bit)))
#define DEFINE_SPINLOCK(x) int x
#define DEFINE_MUTEX(x) int x
#define spin_lock(x) assert(!(*(x))++)
#define spin_unlock(x) assert((*(x))--==1)
#define mutex_lock spin_lock
#define mutex_unlock spin_unlock
#define atomic_t int
#define ATOMIC_INIT(x) (x)
#define atomic_set(p,v) (*(p)=(v))
#define atomic_cmpxchg(p,a,b) __sync_val_compare_and_swap(p,a,b)
#define DECLARE_DELAYED_WORK(x,f) bool x
#define schedule_delayed_work(p,t) ((*(p))=true)
#define cancel_delayed_work_sync(p) ((*(p))=false)
#define get_user(cmd,p) ((cmd)=*(p),0)
#define nonseekable_open(...) 0
#define capable(c) authorized
static bool authorized;
struct file { int f_flags; };
struct inode;
struct proc_ops {
	int (*proc_open)(struct inode *, struct file *);
	ssize_t (*proc_write)(struct file *, const char *, size_t, loff_t *);
	ssize_t (*proc_read)(struct file *, char *, size_t, loff_t *);
	int (*proc_release)(struct inode *, struct file *);
};
struct work_struct;
struct mddev { int degraded, raid_disks; unsigned long recovery; };
struct r1bio { struct mddev *mddev; int sectors; };
struct task { int pid; u64 start_time; unsigned long nvcsw, nivcsw; };
static struct task worker = { .pid=14, .start_time=42 }, *current=&worker;
static u64 now = 5000;
static u64 ktime_get_ns(void) { return now; }
static ssize_t simple_read_from_buffer(char *buf, size_t n, loff_t *offset,
				       void *src, size_t len)
{
	size_t size = min(len - *offset,n);
	memcpy(buf, (char *)src+*offset, size);
	*offset += size;
	return size;
}

#include "observer.inc"

static struct file file = { .f_flags=O_RDWR };
static char capture[64*257];
static struct mddev md = { .raid_disks=2, .recovery=1 };
static struct r1bio bio = { &md, 128 };
static void push(void)
{
	now += 1100000;
	rc01_push(rc01_active, now-1050000, now, 0, &bio, false, -1);
}

int main(void)
{
	loff_t pos = 0;
	u32 epoch;
	assert(rc01_open(NULL,&file)==-EPERM);
	authorized = true;
	assert(!rc01_open(NULL,&file));
	assert(rc01_open(NULL,&file)==-EBUSY);
	assert(rc01_write(NULL,"0",1,NULL)==-ENODATA);
	assert(rc01_read(NULL,capture,sizeof(capture),&pos)==-ENODATA);
	assert(rc01_write(NULL,"1\n",2,NULL)==-EINVAL);
	assert(rc01_write(NULL,"3",1,NULL)==-EINVAL);
	assert(rc01_write(NULL,"1",1,NULL)==1);
	assert(rc01_write(NULL,"1",1,NULL)==-EBUSY);
	assert(rc01_read(NULL,capture,sizeof(capture),&pos)==-EBUSY);
	epoch = rc01_active;
	for (int i=0; i<64; i++)
		push();
	bio.sectors=7;
	push();
	assert(rc01_write(NULL,"0",1,NULL)==1);
	assert(!rc01_active && rc01.h.reason==1);
	assert(rc01_read(NULL,capture,sizeof(capture),&pos)==192);
	assert(rc01_read(NULL,capture,sizeof(capture),&pos)==0);
	assert(fwrite(capture,1,192,stdout)==192);
	assert(!rc01_release(NULL,NULL));
	assert(!rc01_timeout && !rc01.h.count && !rc01_active);
	assert(!rc01_open(NULL,&file));
	assert(rc01_write(NULL,"2",1,NULL)==1);
	rc01_push(epoch, now-1, now, 0, &bio, false, -1);
	assert(!rc01.h.count && rc01_active != epoch && (rc01_active & 1));
	push();
	assert(!rc01_release(NULL,NULL));
	assert(!rc01_timeout && !rc01.h.count && !rc01_active);
	bio.sectors=128;
	for (int test=0; test<7; test++) {
		assert(!rc01_open(NULL,&file));
		assert(rc01_write(NULL,"1",1,NULL)==1);
		push();
		switch (test) {
		case 0:
			now = rc01.h.deadline;
			push();
			assert(!rc01_active && rc01.h.reason==2);
			break;
		case 1:
			rc01_push(rc01_active, now, now, 0, &bio, true, 0);
			assert(!rc01_active && rc01.h.reason==3);
			break;
		case 2:
			rc01_push(rc01_active, now, now, 0, &bio, false, 0);
			assert(!rc01_active && rc01.h.reason==4);
			break;
		case 3:
			worker.start_time++;
			push();
			assert(!rc01_active && rc01.h.reason==5);
			break;
		case 4:
			now += 12*NSEC_PER_SEC;
			rc01_expire(NULL);
			assert(!rc01_active && rc01.h.reason==2);
			break;
		case 5:
			md.recovery=0;
			push();
			assert(!rc01_active && rc01.h.reason==5);
			md.recovery=1;
			break;
		case 6:
			for (int i=1; i<=64*256; i++)
				rc01_push(rc01_active, now, now, 0, &bio, false, -1);
			assert(!rc01_active && rc01.h.reason==6);
			assert(rc01.h.lost==1 && rc01.h.count==256);
			break;
		}
		assert(!rc01_release(NULL,NULL));
	}
	return 0;
}
