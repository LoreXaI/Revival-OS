/* Per-snapshot CPU with two synthetic sysfs roles. No physical devices. */
#define _GNU_SOURCE
#include <time.h>
#include "../../buildroot/full-system/storage-bbl.h"

static long long cpu_ns(void)
{
    struct timespec t;
    if (clock_gettime(CLOCK_PROCESS_CPUTIME_ID,&t)) exit(2);
    return 1000000000LL*t.tv_sec + t.tv_nsec;
}

int main(int argc, char **argv)
{
    if (argc != 2) return 2;
    for (int i=0;i<6;i++) {
        const int n=256;
        const bool healthy=(i==0 || i==3 || i==4);
        FILE *f=fopen("md/rd0/bad_blocks","w");
        if (!f) return 1;
        if (!healthy)
            for (int j=0;j<15;j++) fprintf(f,"%d 128\n",32768+j*128);
        if (fclose(f)) return 1;
        long long start=cpu_ns();
        for (int j=0;j<n;j++) {
            struct bbl_result r=bbl_scan("md");
            char buf[BBL_JSON_SIZE];
            if (r.status!=(healthy ? BBL_CLEAR : BBL_RISK) ||
                r.sectors[0]!=(healthy ? 0u : 1920u) || !bbl_json(&r,buf,sizeof(buf)))
                return 1;
        }
        printf("%s %s %d %lld\n",argv[1],healthy?"clear":"risk",n,cpu_ns()-start);
    }
    return 0;
}
