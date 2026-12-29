static bool observed_diff(struct mddev *mddev, const void *a, const void *b, unsigned int len)
{
	bool diff = raid1_different(mddev, a, b, len);
	audit[COMPARES]++;
	audit[DIFFER] += diff;
	audit[BAD] += diff != (memcmp(a, b, len) != 0);
	return diff;
}

/* Probe lengths smaller than MD's 4 KiB sysfs granularity separately. */
static void test_tails(struct mddev *mddev)
{
	static unsigned char a[PAGE_SIZE + 4] __aligned(4);
	static unsigned char b[PAGE_SIZE + 4] __aligned(4);
	static const unsigned int sizes[] = {1, 15, 16, 17, 511, 512, 4095, 4096};
	unsigned int i, j;
	for (i = 0; i < ARRAY_SIZE(sizes); ++i) {
		unsigned int n = sizes[i];
		for (j = 0; j < 2; ++j) {
			b[n + j] = 1;
			audit[BAD] += raid1_different(mddev, a + j, b + j, n);
			b[n + j - 1] = 1;
			audit[BAD] += !raid1_different(mddev, a + j, b + j, n);
			b[n + j] = b[n + j - 1] = 0;
			audit[TESTS] += 2;
		}
	}
}
