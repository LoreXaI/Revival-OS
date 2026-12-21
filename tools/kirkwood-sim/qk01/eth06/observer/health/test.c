#include "health.h"
#include <stdio.h>
#include <string.h>
#define B(x) ((struct bytes){x,sizeof(x)-1})
#define TEST(x) do { ++tests; if(!(x)) { fprintf(stderr,"FAIL line %d\n",__LINE__);return 1; } } while(0)
#define VALID B("v1 2000 0 0 0 0 0\n")
#define UP B("2000.99 777.00\n")
#define IDLE B("idle\n")
#define GOOD "21 sda spinning 201 37 passed good - -\n"
#define OTHER "32 sdb spinning 2000 40 passed good - -\n"
#define PUB(x) B("2000\n" OTHER x)
#define MDFAIL(f,b) do { struct health_md t=m;t.f=b;TEST(health_md_check(&t)==HALT); } while(0)
#define BAD(f,b) do { struct health_members t=h;t.f=b;TEST(health_member_check(&t,a)==HALT); } while(0)
int main(void)
{
    int tests=0;
    struct health_md m={VALID,UP,B("tmpfs foo\n/dev/md0 /srv/revival/data ext4 rw,x 0 0\n"),
        IDLE,B("raid1\n"),B("2\n"),B("0\n"),B("max\n"),B("1000 (system)\n"),
        B("200000 (system)\n"),B("0\n"),B("0\n"),B("0\n")};
    TEST(health_md_check(&m)==REQUIRE_THERMAL);
    m.gate=B("v1 1670 1 1 0 1 1\n");
    TEST(health_md_check(&m)==REQUIRE_THERMAL);
    m.gate=B("v1 1969 0 0 0 0 1\n");
    TEST(health_md_check(&m)==REQUIRE_THERMAL);
    m.gate=VALID;
    MDFAIL(gate,B("v1 1970 0 0 0 0 1\n"));
    MDFAIL(gate,B("v1 1669 1 0 0 0 0\n"));
    MDFAIL(gate,B("v1 2001 0 0 0 0 0\n"));
    MDFAIL(gate,B("v1 1999 0 0 1 0 0\n"));
    MDFAIL(gate,B("v1 2000 0 0 0 2 0\n"));
    MDFAIL(gate,B("v1 2000 0 0 0 0 0 extra\n"));
    MDFAIL(gate,B("v1 2000 0 0 0 0 0"));
    MDFAIL(gate,B("v1 2000 0 0 0 0 0\0\n"));
    MDFAIL(gate,B("v1 1999999999999 0 0 0 0 0\n"));
    MDFAIL(uptime,B("18446744073709551616.00 2.00\n"));
    MDFAIL(uptime,B("2000\n"));
    MDFAIL(mounts,B("/dev/md0 /srv/revival/data ext4 ro,foo 0 0\n"));
    MDFAIL(action,B("check\n")); MDFAIL(level,B("raid5\n")); MDFAIL(disks,B("1\n"));
    MDFAIL(min,B("1\n")); MDFAIL(max,B("0\n")); MDFAIL(speed_min,B("1000\n"));
    MDFAIL(speed_max,B("200000\n")); MDFAIL(degraded,B("1\n")); MDFAIL(mismatch,B("1\n"));
    MDFAIL(ext4_errors,B("1\n")); MDFAIL(ext4_errors,((struct bytes){0}));
    struct health_members h={UP,{B("21\n"),B("32\n")},PUB(GOOD),
        {B("in_sync\n"),B("in_sync\n")},ABSENT,ABSENT,ABSENT,ABSENT};
    unsigned a[2];
    TEST(health_member_check(&h,a)==REQUIRE_IDENTITY && a[0]==1799 && a[1]==0);
    /* Bound the publication itself as well as each attribute. */
    struct health_members edge=h;
    edge.publication=B("1670\n32 sdb spinning 1670 40 passed good - -\n" GOOD);
    TEST(health_member_check(&edge,a)==REQUIRE_IDENTITY);
    BAD(publication,B("1669\n32 sdb spinning 1669 40 passed good - -\n" GOOD));
    BAD(publication,B("2001\n" OTHER GOOD));
    BAD(publication,B("1999\n" OTHER GOOD));
    edge.diskseq[0]=B("0\n");
    edge.publication=PUB("0 sda spinning 201 37 passed good - -\n");
    TEST(health_member_check(&edge,a)==HALT);
    BAD(diskseq[1],B("21\n")); BAD(diskseq[0],B("23\n")); BAD(publication,PUB(GOOD GOOD));
    BAD(publication,PUB("21 sda spinning 200 37 passed good - -\n"));
    BAD(publication,PUB("21 sda spinning 2001 37 passed good - -\n"));
    BAD(publication,PUB("21 sda standby - - passed good - -\n"));
    BAD(publication,PUB("21 sda spinning 201 37 failed good - -\n"));
    BAD(publication,PUB("21 sda spinning 201 37 passed attention - -\n"));
    BAD(publication,PUB("21 sda spinning 201 37 passed good -\n"));
    BAD(state[0],B("spare\n")); BAD(state[1],B("faulty\n"));
    BAD(shutdown,PRESENT); BAD(maintenance,PRESENT); BAD(layout_hold,UNREADABLE);
    BAD(layout_pending,PRESENT);
    TEST(health_after_identity(IDLE)==REQUIRE_OBSERVATIONS);
    TEST(health_after_identity(B("repair\n"))==HALT);
    char out[64],*argv[]={"health",NULL};
    TEST(health_prefix(out,sizeof(out),1,123,456)==10 && !strcmp(out,"a=123,456 "));
    TEST(health_prefix(out,sizeof(out),2,123,456)==0 && !*out);
    TEST(health_prefix(out,4,1,123,456)<0 && !*out);
    TEST(health_prefix(out,sizeof(out),1,1,456)<0);
    TEST(guard_health(1,argv)!=0);
    printf("%d assertions PASS, offline fixtures only\n",tests);
    return 0;
}
