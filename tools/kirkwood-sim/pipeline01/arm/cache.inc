/* Included only by the synthetic guest's probe. Warm on a separate OFD.
 * One 4 KiB checked page read per requested cached page. */
#include <sys/mman.h>
static int prepare(unsigned stride, unsigned offset)
{
	unsigned char vec[5120];
	unsigned hot = 0;
	int fd = open("/tmp/data/big",O_RDONLY);
	CHECK(fd >= 0);
	CHECK(!posix_fadvise(fd,0,0,POSIX_FADV_RANDOM));
	for (unsigned i=0; i<5120; i++)
		if (stride && i>=offset && !(((i-offset)/stride)&1))
			CHECK(pread(fd,buf,4096,i*4096) == 4096);
	void *p = mmap(NULL,20*M,PROT_READ,MAP_PRIVATE,fd,0);
	CHECK(p != MAP_FAILED && !mincore(p,20*M,vec));
	for (unsigned i=0; i<5120; i++) {
		CHECK((vec[i]&1) == (stride && i>=offset && !(((i-offset)/stride)&1)));
		hot += vec[i]&1;
	}
	CHECK(!munmap(p,20*M) && !close(fd));
	printf("RESIDENT %u %u %u 5120\n",stride,offset,hot);
	return 0;
}
