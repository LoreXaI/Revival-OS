// SPDX-License-Identifier: GPL-2.0-only
/* Offline feasibility prototype. Only for the pinned H3 and 03B-C builds.
 * The single negative init return is intentional. OOT taint is permanent.
 */
#include <linux/module.h>
#include <linux/mv643xx_eth.h>
#include <linux/of.h>
#include <linux/of_platform.h>
#include <linux/platform_device.h>
#include "profile.h"

static_assert(sizeof(struct mv643xx_eth_shared_private) == 24);
static_assert(offsetof(struct mv643xx_eth_shared_private, tx_bw_control) == 12);

static int __init observe(const char *path, resource_size_t start)
{
	const struct mv643xx_eth_shared_private *shared;
	struct platform_device *pdev;
	struct device_node *node;
	const struct resource *res;
	struct device *dev;
	int value = -ENODEV;

	node = of_find_node_by_path(path);
	if (!node)
		return -ENODEV;
	pdev = NULL;
	if (of_device_is_available(node) &&
	    of_device_is_compatible(node, "marvell,kirkwood-eth"))
		pdev = of_find_device_by_node(node);
	of_node_put(node);
	if (!pdev)
		return -ENODEV;

	dev = &pdev->dev;
	if (!device_trylock(dev)) {
		value = -EBUSY;
		goto put;
	}
	if (!device_is_bound(dev) || !dev->driver ||
	    strcmp(dev->driver->name, MV643XX_ETH_SHARED_NAME))
		goto unlock;
	res = platform_get_resource(pdev, IORESOURCE_MEM, 0);
	if (!res || res->start != start || resource_size(res) != 0x4000)
		goto unlock;
	shared = platform_get_drvdata(pdev);
	if (!shared)
		goto unlock;

	value = READ_ONCE(shared->tx_bw_control);
	if (value != TX_BW_CONTROL_ABSENT && value != TX_BW_CONTROL_OLD_LAYOUT &&
	    value != TX_BW_CONTROL_NEW_LAYOUT)
		value = -ENODATA;
unlock:
	device_unlock(dev);
put:
	put_device(dev);
	return value;
}

static int __init hw_tx_observe_init(void)
{
	int ge0, ge1;

	ge0 = observe("/ocp@f1000000/ethernet-controller@72000", 0xf1072000);
	if (ge0 < 0)
		return ge0;
	ge1 = observe("/ocp@f1000000/ethernet-controller@76000", 0xf1076000);
	if (ge1 < 0)
		return ge1;
	pr_info("HW-TX-02 v1 tx_bw_control GE0=%d GE1=%d\n", ge0, ge1);
	/* Never become a live module, including on !CONFIG_MODULE_UNLOAD. */
	return -ECANCELED;
}
module_init(hw_tx_observe_init);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("H3 HW-TX-02 cached Marvell probe results (one shot)");
