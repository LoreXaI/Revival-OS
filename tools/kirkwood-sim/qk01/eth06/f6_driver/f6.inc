/* Diagnostic H3 only. Built in, single core, normal softirq processing.
 * Store is a net_device sysfs operation serialized under RTNL. Neither ISR
 * nor the DMA engine consumes this mode. Changing it needs no ring mutation.
 */
#if defined(CONFIG_SMP) || !defined(CONFIG_PREEMPT_NONE) || !defined(CONFIG_MV643XX_ETH_F25)
#error "F6 requires H3 UP PREEMPT_NONE and the F25/T0 build"
#endif
#define F6_ARM 4U
#define F6_RX  2U
#define F6_TX  1U

static int f6_set(struct mv643xx_eth_private *mp, const char *val, size_t count)
{
	unsigned int i, mode = 0;
	int ret = 0;

	if (!val || (count != 3 && (count != 4 || val[3] != '\n')))
		return -EINVAL;
	for (i = 0; i < 3; i++) {
		if (val[i] != '0' && val[i] != '1')
			return -EINVAL;
		mode = (mode << 1) | (val[i] - '0');
	}
	if (system_state != SYSTEM_RUNNING ||
	    mp->dev->reg_state != NETREG_REGISTERED)
		return -EBUSY;
	if (READ_ONCE(mp->f6_mode) == mode)
		return 0;

	mutex_lock(&f25_lock);
	local_bh_disable();
	if (t0_stride || t0_pending || t0_period || f25_prepared ||
	    f25_readers || mv_f25_active)
		ret = -EBUSY;
	else
		WRITE_ONCE(mp->f6_mode, mode);
	local_bh_enable();
	mutex_unlock(&f25_lock);
	return ret;
}
