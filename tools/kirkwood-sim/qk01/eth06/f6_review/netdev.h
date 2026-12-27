/* SPDX-License-Identifier: GPL-2.0-only */
/* Inject two synthetic per-device attributes, no MMIO or networking. */
#ifdef NDEBUG
#error "run with assertions"
#endif
#define CONFIG_MV643XX_ETH_T0
#define NETREG_REGISTERED 1
#define mod_timer(...) abort()
#define CAP_NET_ADMIN 12
static int admin = 1, has_rtnl, external_rtnl, bh, locks, writes;
static int boot_phase = SYSTEM_RUNNING;
#undef system_state
#define system_state boot_phase
#undef local_bh_disable
#undef local_bh_enable
#define local_bh_disable() do { assert(!bh++); } while (0)
#define local_bh_enable() do { assert(bh-- == 1); } while (0)
#undef mutex_lock
#define mutex_lock(p) do { assert(!(*(p))++); locks++; } while (0)
#undef WRITE_ONCE
#define WRITE_ONCE(p,v) (writes++, READ_ONCE(p)=(v))
static int rtnl_trylock(void)
{
    assert(!has_rtnl);
    if (external_rtnl)
        return 0;
    has_rtnl = 1;
    return 1;
}
static void rtnl_unlock(void) { assert(has_rtnl-- == 1); }
static int capable(int cap) { assert(cap == CAP_NET_ADMIN); return admin; }
struct device { struct net_device *dev; };
struct net_device {
    int ifindex, reg_state;
    struct mv643xx_eth_private *private;
};
struct mv643xx_eth_private {
    int oom, rx_oom;
    struct net_device *dev;
    int port_num;
    unsigned int f6_mode;
};
struct attribute { int mode; };
struct device_attribute {
    struct attribute attr;
    ssize_t (*show)(struct device *, struct device_attribute *, char *);
    ssize_t (*store)(struct device *, struct device_attribute *, const char *, size_t);
};
struct attribute_group { struct attribute **attrs; };
#define DEVICE_ATTR(n,m,g,s) struct device_attribute dev_attr_##n = {{m},g,s}
#define to_net_dev(d) ((d)->dev)
#define netdev_priv(n) ((n)->private)
#define sysfs_emit(buf, ...) snprintf(buf, PAGE_SIZE, __VA_ARGS__)
