/* Sequential adapter for the real CB admission and release bodies in RX2.
 * Checks borrowed pointer lifetime in sequential calls. The RCU wait and locks are not emulated. */
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>

#define check(cond) do { if (!(cond)) { fprintf(stderr, "VETO %s\n", #cond); exit(2); } } while (0)
typedef uint32_t u32;
typedef uint8_t u8;
typedef unsigned atomic_t;
#define ETH_DATA_LEN 1500
#define __user
struct driver { const char *name; };
struct parent { struct driver *driver; };
struct net_device {
    struct { struct parent *parent; } dev;
    unsigned ifindex, mtu;
    int running, present, carrier;
};
struct inode { int unused; };
struct file { int f_flags; };
static struct driver driver = {"mv643xx_eth_port"};
static struct parent parent = {&driver};
static struct net_device ports[2];
static bool admin, rx_owned;
static u32 rx_profile;
static struct file *rx_pin;
static unsigned rx_active, rx_ctl, rxpage_lock, rlock;
static unsigned lookups, drains, rejected, invalidated;
static struct net_device *rx_port;
static atomic_t cb_seen, cb_eligible, cb_copied;
struct notifier_block {
    int (*notifier_call)(struct notifier_block *, unsigned long, void *);
};
static int registration_failure, proc_failure, registered;
#define __init
static int register_netdevice_notifier(struct notifier_block *block)
{
    check(!registered && block->notifier_call);
    if (registration_failure)
        return -EBUSY;
    registered = 1;
    return 0;
}
static void unregister_netdevice_notifier(struct notifier_block *block)
{
    check(registered && block->notifier_call);
    registered = 0;
}
#define proc_create(name,mode,dir,ops) mock_create(name,mode)
static bool mock_create(const char *name, int mode)
{
    check(!strcmp(name,"revival_rx2") && mode == 0600 && registered);
    return !proc_failure;
}
#define netdev_notifier_info_to_dev(info) (info)
enum { NOTIFY_DONE, NETDEV_UNREGISTER, NETDEV_GOING_DOWN, NETDEV_CHANGEMTU, NETDEV_CHANGENAME, NETDEV_CHANGE };
#define U32_MAX UINT32_MAX
#define capable(cap) admin
#define nonseekable_open(i,f) 0
#define copy_from_user(a,b,n) (memcpy((a),(b),(n)),0)
#define copy_to_user(a,b,n) (memcpy((a),(b),(n)),0)
#define READ_ONCE(v) (v)
#define WRITE_ONCE(v,x) ((v) = (x))
#define atomic_set(p,v) (*(p) = (v))
#define atomic_add(v,p) (*(p) += (v))
#define atomic_read(p) (*(p))
#define smp_load_acquire(p) (*(p))
#define smp_store_release(p,v) do { check(rlock && rxpage_lock && rx_port); *(p)=(v); } while (0)
#define spin_lock(p) check(!(*(p))++)
#define spin_unlock(p) check((*(p))-- == 1)
#define mutex_lock(p) spin_lock(p)
#define mutex_unlock(p) spin_unlock(p)
#define wait_event(w,c) check(c)
#define netif_running(port) ((port)->running)
#define netif_device_present(port) ((port)->present)
#define netif_carrier_ok(port) ((port)->carrier)
#define rtnl_lock() spin_lock(&rlock)
#define rtnl_unlock() spin_unlock(&rlock)
#define fget(fd) NULL
#define fput(pin) check(0)
#define rx_file_ok(pin,sel) false
#define __dev_get_by_index(ns,index) lookup(index)

static void *memchr_inv(void *data, int val, size_t count)
{
    u8 *p = data;
    for (size_t i = 0; i < count; i++)
        if (p[i] != val)
            return p+i;
    return NULL;
}
static struct net_device *lookup(unsigned index)
{
    check(rlock);
    for (unsigned i = 0; i < 2; i++)
        if (ports[i].ifindex == index) {
            lookups++;
            return &ports[i];
        }
    return NULL;
}
static void synchronize_net(void)
{
    check(rx_ctl && !rxpage_lock && !rx_profile && !rx_port && rx_owned);
    drains++;
}
#include "gate.inc"

static struct file owner = {O_RDWR};
static ssize_t arm(struct rx_select sel)
{
    ssize_t rc = rx_arm(&owner, (const char *)&sel, sizeof(sel), NULL);
    check(!rxpage_lock && !rlock && !rx_ctl);
    return rc;
}
static void reject(struct rx_select sel, ssize_t expected)
{
    check(arm(sel) == expected);
    check(!rx_port && !rx_profile);
    rejected++;
}
int main(void)
{
    registration_failure = 1;
    check(rx_init() == -EBUSY && !registered);
    registration_failure = 0;
    proc_failure = 1;
    check(rx_init() == -ENOMEM && !registered);
    proc_failure = 0;
    check(rx_init() == 0 && registered);
    ports[0] = (struct net_device){.dev.parent=&parent, .ifindex=7, .mtu=1500,
                                   .running=1, .present=1, .carrier=1};
    ports[1] = ports[0];
    ports[1].ifindex = 14;
    check(rx_open(NULL, &owner) == -EPERM);
    admin = true;
    owner.f_flags = O_RDONLY;
    check(rx_open(NULL, &owner) == -EPERM);
    owner.f_flags = O_RDWR;
    check(!rx_open(NULL, &owner));
    check(rx_open(NULL, &owner) == -EBUSY);
    struct rx_select a = {.mode=31, .fd=7};
    check(rx_arm(&owner,(const char *)&a,sizeof(a)-1,NULL) == -EINVAL);
    u32 r[7];
    check(rx_state(&owner,(char *)r,sizeof(r)-1,NULL) == -EINVAL);
    reject((struct rx_select){.mode=31}, -EINVAL);
    reject((struct rx_select){.mode=31, .fd=UINT_MAX}, -EINVAL);
    reject((struct rx_select){.mode=32, .fd=7, .major=9}, -EINVAL);
    reject((struct rx_select){.mode=31, .fd=7, .minor=3}, -EINVAL);
    reject((struct rx_select){.mode=31, .fd=7, .uuid={1}}, -EINVAL);
    reject((struct rx_select){.mode=31, .fd=8}, -ENODEV);
    reject((struct rx_select){.mode=33, .fd=7}, -EINVAL);
    ports[0].mtu = 1492;
    reject(a, -ENODEV);
    ports[0].mtu = 1500;
    ports[0].present = 0;
    reject(a, -ENODEV);
    ports[0].present = 1;
    ports[0].carrier = 0;
    reject(a, -ENODEV);
    ports[0].carrier = 1;
    ports[0].running = 0;
    reject(a, -ENODEV);
    ports[0].running = 1;
    driver.name = "other";
    reject(a, -ENODEV);
    driver.name = "mv643xx_eth_port";
    admin = false;
    reject(a, -EPERM);
    admin = true;
    check(!rx_release(NULL,&owner));

    for (unsigned m = 31; m <= 32; m++)
        for (int i = 0; i < 2; i++)
          for (int event = 0; event <= NETDEV_CHANGENAME; event++) {
            struct net_device *p = ports+i;
            u32 snap[7];
            check(!rx_open(NULL,&owner));
            check(!cb_seen && !cb_eligible && !cb_copied && !revival_cb_mode(p));
            a.mode = m;
            a.fd = p->ifindex;
            check(arm(a) == sizeof(a));
            check(arm(a) == -EBUSY);
            check(rx_port == p);
            check(!revival_rx_vector() && revival_cb_mode(p) == m-30);
            check(!revival_cb_mode(ports+1-i));
            revival_cb_count(p,m-30,16,8,4);
            check(rx_state(&owner,(char *)snap,sizeof(snap),NULL) == sizeof(snap));
            check(snap[1] == m && !snap[2] && snap[3] == p->ifindex);
            check(snap[4] == 16 && snap[5] == 8 && snap[6] == 4);
            rtnl_lock();
            rx_nb.notifier_call(&rx_nb, NETDEV_UNREGISTER, ports+1-i);
            rx_nb.notifier_call(&rx_nb, NETDEV_CHANGE, p);
            check(revival_cb_mode(p) == m-30);
            if (event) {
                rx_nb.notifier_call(&rx_nb, event, p);
                check(!revival_cb_mode(p) && !rx_port && rx_profile == U32_MAX);
                invalidated++;
            }
            rtnl_unlock();
            if (event) {
                /* A late counter callback from the previous quantum may
                 * still complete, without reviving or reusing the gate. */
                revival_cb_count(p,m-30,1,1,1);
                check(rx_state(&owner,(char *)snap,sizeof(snap),NULL) == sizeof(snap));
                check(snap[1] == U32_MAX && !snap[3] && snap[4] == 17);
                check(arm(a) == -EBUSY);
            }
            check(!rx_release(NULL,&owner));
            check(!rx_profile && !rx_port && !rx_owned && !revival_cb_mode(p));
        }
    check(drains == 20 && invalidated == 16);
    printf("{\"initialization_cases\":3,\"lookups\":%u,\"invalidated\":%u,\"drains\":%u,\"rejected\":%u}\n",
           lookups,invalidated,drains,rejected);
}
