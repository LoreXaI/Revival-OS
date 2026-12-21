/* ARM32 userspace fixture. Replaces Linux services, not the capture logic. */
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <netinet/ip.h>
#include <netinet/tcp.h>
#include <unistd.h>
#include <stdint.h>
#include <stdbool.h>
#include <time.h>
#include <limits.h>
#include <stddef.h>
#include <string.h>
#include <errno.h>
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/types.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef unsigned long long u64;
#define unlikely(e) __builtin_expect(!!(e),0)
#define likely(e) __builtin_expect(!!(e),1)
#define __user
#define __init
#define noinline __attribute__((noinline))
#define CONFIG_MV643XX_ETH_F25
#define CONFIG_PREEMPT_NONE
#define CONFIG_PROC_FS
#define PAGE_SIZE 4096
#define U32_MAX UINT32_MAX
#define U16_MAX UINT16_MAX
#define READ_ONCE(p) (*(volatile __typeof__(p) *)&(p))
#define WRITE_ONCE(p,v) (READ_ONCE(p)=(v))
#define ARRAY_SIZE(x) (sizeof(x)/sizeof(x[0]))
#define min(a,b) ((a)<(b)?(a):(b))
#define min_t(t,a,b) min((t)(a),(t)(b))
#define BUILD_BUG_ON(x) _Static_assert(!(x),#x)
#define scnprintf snprintf
#define DEFINE_MUTEX(n) int n
#define mutex_lock(p) assert(!(*(p))++)
#define mutex_unlock(p) assert((*(p))--==1)
#define local_bh_disable() ((void)0)
#define local_bh_enable() ((void)0)
static int masked;
#define local_irq_save(x) do { (x)=masked; masked=1; } while(0)
#define local_irq_restore(x) do { assert(masked); masked=(x); } while(0)
#define system_state 2
#define SYSTEM_RUNNING 2
#define module_param_named(...)
#define module_param_cb(...)
#define late_initcall(...)
#define GFP_KERNEL 0
#define kmalloc(n,f) malloc(n)
#define kfree free
#define pde_data(i) ((i)->data)
#define nonseekable_open(...) 0
#define copy_to_user(d,s,n) (memcpy((d),(s),(n)),0)
#define proc_mkdir(...) ((struct proc_dir_entry *)1)
#define proc_create_data(...) 1
#define remove_proc_subtree(...)
struct inode { void *data; };
struct file { void *private_data; };
struct proc_ops {
  int (*proc_open)(struct inode *,struct file *);
  ssize_t (*proc_read)(struct file *,char *,size_t,loff_t *);
  int (*proc_release)(struct inode *,struct file *);
};
struct kernel_param;
struct kernel_param_ops {
  int (*set)(const char *,const struct kernel_param *);
  int (*get)(char *,const struct kernel_param *);
};
#define ETH_P_IP 0x0800
#define ETH_HLEN 14
struct net_device { int ifindex; };
struct sk_buff { u16 protocol,gso_segs; u32 len,seq; u8 data[128]; };
struct sock { int sk_family; u32 sk_rcv_saddr,sk_daddr; u16 sk_num,sk_dport; int icsk_ca_state; };
#define net_eq(a,b) true
#define TCP_SKB_CB(p) (p)
#define inet_csk(p) (p)
#define skb_is_gso(p) ((p)->gso_segs>1)
#define skb_shinfo(p) (p)
#define ip_is_fragment(p) (ntohs((p)->frag_off)&0x3fff)
static int skb_copy_bits(struct sk_buff *s,int o,void *d,size_t n) {
  if (o+n>s->len || o+n>sizeof(s->data)) return -1;
  memcpy(d,s->data+o,n);
  return 0;
}
static int strscpy(char *d,const char *s,size_t n) {
  if(strlen(s)>=n) return -1;
  strcpy(d,s);
  return strlen(s);
}
static int kstrtou32(const char *s,int b,u32 *out) {
  char *p;
  errno=0;
  unsigned long n=strtoul(s,&p,b);
  if(*s=='-' || s==p || *p || errno || n>UINT32_MAX) return -EINVAL;
  *out=n;
  return 0;
}
#define kstrtouint kstrtou32
static u64 ticks;
static int live, peak, fail_at=-1, calls, real_clock;
static u64 now(clockid_t id) {
  struct timespec ts;
  assert(!clock_gettime(id,&ts));
  return ts.tv_sec * 1000000000ULL + ts.tv_nsec;
}
static u64 ktime_get_ns(void) {
  ++ticks;
  return real_clock ? now(CLOCK_MONOTONIC) : ticks;
}
static void *vzalloc(size_t n) {
  assert(!masked);
  if(calls++==fail_at) return NULL;
  u32 *p=calloc(1,n+sizeof(u64));
  assert(p);
  *p=n;
  for(size_t i=0;i<n;i+=4096) ((volatile char *)(p+2))[i]=0;
  live+=n;
  if(live>peak) peak=live;
  return p+2;
}
static void vfree(void *p) {
  assert(!masked);
  if(p){u32 *b=(u32 *)p-2;live-=*b;free(b);}
}
