/* SPDX-License-Identifier: GPL-2.0-only */
/* qemu-arm userspace. Mock only OF, driver core, logging and resource metadata. */
#include <assert.h>
#include <errno.h>
#include <stddef.h>
#include <stdio.h>
#include <stdint.h>
#include <string.h>

typedef uint32_t resource_size_t;
typedef uint32_t u32;
#define __iomem
#define __init
#define MV643XX_ETH_SHARED_NAME "mv643xx_eth"
#define IORESOURCE_MEM 0x200
#include "profile.h"
struct device_node { int id; };
struct driver { const char *name; };
struct device { struct driver *driver; };
struct platform_device { struct device dev; };
struct resource { uint32_t start, size; };

enum fault { OK, NO_NODE, DISABLED, INCOMPATIBLE, NO_DEVICE, BUSY, UNBOUND,
	     NO_DRIVER, OTHER_DRIVER, NO_REG, BAD_BASE, BAD_SIZE, NO_PRIVATE,
	     BAD_HIGH, BAD_LOW };
static enum fault fault;
static int port, failed_port, nodes, refs, held, reads, logs;
static struct device_node node;
static struct driver driver;
static struct platform_device pdev;
static struct resource res;
static struct mv643xx_eth_shared_private records[2];
#define fails(kind) (port == failed_port && fault == (kind))

static struct device_node *of_find_node_by_path(const char *path)
{
	assert(!held && !nodes && !refs);
	port++;
	assert(port < 2);
	assert(!strcmp(path, port ? "/ocp@f1000000/ethernet-controller@76000"
				    : "/ocp@f1000000/ethernet-controller@72000"));
	if (fails(NO_NODE))
		return NULL;
	nodes++;
	return &node;
}
#define of_device_is_available(n) (!fails(DISABLED))
#define of_device_is_compatible(n, s) (!strcmp(s, "marvell,kirkwood-eth") && !fails(INCOMPATIBLE))
#define of_node_put(n) (nodes--)
static struct platform_device *of_find_device_by_node(struct device_node *n)
{
	assert(nodes == 1 && n == &node);
	if (fails(NO_DEVICE))
		return NULL;
	driver.name = fails(OTHER_DRIVER) ? "mv643xx_eth_port" : MV643XX_ETH_SHARED_NAME;
	pdev.dev.driver = fails(NO_DRIVER) ? NULL : &driver;
	refs++;
	return &pdev;
}
#define device_trylock(d) (fails(BUSY) ? 0 : ++held)
#define device_is_bound(d) (held == 1 && !fails(UNBOUND))
#define device_unlock(d) (held--)
#define put_device(d) (refs--)
static struct resource *platform_get_resource(struct platform_device *p, int type, int i)
{
	assert(p == &pdev && held == 1 && refs == 1 && type == IORESOURCE_MEM && !i);
	res.start = (port ? 0xf1076000 : 0xf1072000) + fails(BAD_BASE);
	res.size = 0x4000 - fails(BAD_SIZE);
	return fails(NO_REG) ? NULL : &res;
}
#define resource_size(r) ((r)->size)
#define platform_get_drvdata(p) (fails(NO_PRIVATE) ? NULL : &records[port])
#define READ_ONCE(v) (assert(held == 1 && refs == 1), ++reads, (v))
#define pr_info(fmt,a,b) do { assert(!held && !refs && !nodes && reads == 2); \
	assert((a) == records[0].tx_bw_control && (b) == records[1].tx_bw_control); logs++; } while (0)
#include "body.inc"

static void check(int a, int b, int index, enum fault f)
{
	records[0].tx_bw_control = a;
	records[1].tx_bw_control = b;
	fault = f;
	failed_port = index;
	port = -1;
	reads = logs = 0;
	if (f == BAD_HIGH || f == BAD_LOW)
		records[index].tx_bw_control = f == BAD_HIGH ? 3 : -1;
	int rc = hw_tx_observe_init();
	assert(!nodes && !refs && !held);
	assert(logs == (f == OK));
	assert(reads == (f == OK ? 2 : index + (f >= BAD_HIGH)));
	assert(rc == (f == OK ? -ECANCELED : f == BUSY ? -EBUSY :
		      f >= BAD_HIGH ? -ENODATA : -ENODEV));
}

int main(void)
{
	for (int a = 0; a < 3; a++)
		for (int b = 0; b < 3; b++)
			check(a, b, -1, OK);
	for (int i = 0; i < 2; i++)
		for (int f = NO_NODE; f <= BAD_LOW; f++)
			check(0, 2, i, f);
	printf("valid_pairs=9 rejected=%d\n", 2*BAD_LOW);
}
