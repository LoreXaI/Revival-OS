/* GPL-3.0-or-later. Included only in the isolated ARM926 program. */
#include <sys/mman.h>
#include <sys/resource.h>
#include <sys/wait.h>
#define BIG "/tmp/data/big"
#define SLAB (M/8)

static int tested(int fd, unsigned off, unsigned n)
{
	CHECK(pread(fd,buf,n,off)==(int)n);
	for (unsigned j=0;j<n;j+=4096)
		CHECK(!memcmp(buf+j,ref+(off+j)%(8*M),4096));
	return 0;
}

static int partner(int link)
{
	int fd=open(BIG,O_RDONLY);
	char c;
	CHECK(fd>=0 && read(link,&c,1)==1);
	for (unsigned i=0;i<32;i++) {
		unsigned long long start=now();
		CHECK(!tested(fd,30*M+i*4096,4096));
		printf("PEER %llu\n",now()-start);
		usleep(1000);
	}
	CHECK(!close(fd));
	return 0;
}

static int extra(int id)
{
	unsigned start=0, stop=160, pressure=211*M;
	int f=open("/mnt/payload",O_RDONLY), x=-1, fd, p[2], st;
	volatile unsigned char *mem=NULL;
	pid_t child=-1;
	CHECK(f>=0 && read(f,ref,8*M)==8*M && !close(f));
	if (id==1) stop=4;
	if (id==2) stop=128;
	if (id==3) stop=130;
	if (id==4 || id==5 || id==11 || id==13 || id==14) stop=320;
	if (id==5) {
		mem=mmap(NULL,pressure,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
		CHECK(mem!=MAP_FAILED);
		for (unsigned i=0;i<pressure;i+=4096) mem[i]=(i>>12)^0x5a;
	}
	if (id==6) start=4096;
	if (id==7) start=128*M/1024;
	if (id==8) {
		CHECK(!pipe(p));
		child=fork();
		CHECK(child>=0);
		if (!child) {
			close(p[1]);
			int rc=partner(p[0]);
			fflush(stdout);
			_exit(rc);
		}
		close(p[0]);
	}
	fd=open(BIG,O_RDONLY);
	CHECK(fd>=0);
	unsigned nbytes=0;
	for (unsigned i=0;i<stop;i++) {
		if (i==118 && id==8) CHECK(write(p[1],"r",1)==1 && !close(p[1]));
		if (i==130) {
			switch (id) {
			case 9:
				x=open(BIG,O_RDWR);
				CHECK(x>=0 && pwrite(x,ref,4096,24*M)==4096);
				break;
			case 10:
				x=open(BIG,O_RDWR);
				CHECK(x>=0);
				mem=mmap(NULL,4096,PROT_READ|PROT_WRITE,MAP_SHARED,x,24*M);
				CHECK(mem!=MAP_FAILED && !close(x));
				break;
			case 11:
				CHECK(!close(fd));
				fd=open(BIG,O_RDONLY);
				CHECK(fd>=0);
				break;
			case 12:
				CHECK(!tested(fd,26*M,SLAB));
				nbytes+=SLAB;
				break;
			case 13:
				CHECK(!posix_fadvise(fd,0,0,POSIX_FADV_NORMAL));
				break;
			case 15:
				CHECK(!truncate(BIG,18*M));
				stop=144;
				break;
			}
		}
		if (i==140 && id==9) {
			CHECK(!close(x) && !tested(fd,24*M,4096));
			nbytes+=4096;
		}
		if (i==140 && id==10) CHECK(!munmap((void *)mem,4096));
		CHECK(!tested(fd,start+i*SLAB,SLAB));
		nbytes+=SLAB;
	}
	if (child>0) CHECK(waitpid(child,&st,0)==child && WIFEXITED(st) && !WEXITSTATUS(st));
	if (id==5) {
		for (unsigned i=0;i<pressure;i+=4096) CHECK(mem[i]==(unsigned char)((i>>12)^0x5a));
		CHECK(!munmap((void *)mem,pressure));
	}
	if (id==15 || stop==320) CHECK(!pread(fd,buf,SLAB,stop*SLAB));
	CHECK(!close(fd));
	if (id==15) {
		x=open(BIG,O_RDWR);
		CHECK(x>=0);
		for (unsigned j=18*M;j<40*M;j+=SLAB)
			CHECK(pwrite(x,ref+j%(8*M),SLAB,j)==SLAB);
		CHECK(!fsync(x));
		for (unsigned j=0;j<40*M;j+=SLAB) CHECK(!tested(x,j,SLAB));
		CHECK(!close(x));
		puts("RESTORED-40");
	}
	printf("DATA-OK %u\n",nbytes);
	return 0;
}

int main(int argc,char **argv)
{
	struct rusage ru;
	CHECK(argc==3);
	unsigned long long start=now();
	int rc;
	if (!strcmp(argv[1],"edge"))
		rc=extra(atoi(argv[2]));
	else if (!strcmp(argv[1],"perm") || !strcmp(argv[1],"seq")) {
		int ord=!strcmp(argv[1],"perm");
		argv[1]="nfs";
		rc=ord ? ordered(argc,argv) : regular(argc,argv);
	} else if (!strcmp(argv[1],"seed"))
		rc=prepare(atoi(argv[2]),4352);
	else
		rc=regular(argc,argv);
	CHECK(!rc && !getrusage(RUSAGE_SELF,&ru));
	printf("COST %llu %llu\n",now()-start,
		1000000ULL*(ru.ru_utime.tv_sec+ru.ru_stime.tv_sec)+
		ru.ru_utime.tv_usec+ru.ru_stime.tv_usec);
	return 0;
}
