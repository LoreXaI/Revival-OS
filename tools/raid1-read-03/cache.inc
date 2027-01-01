static void reclaim(unsigned kib)
{
    FILE *f=fopen("/proc/vmstat","r");
    unsigned k=0,direct=0,free_pages=0,inactive=0;
    char line[160];
    OK(f);
    while(fgets(line,sizeof(line),f)){
        sscanf(line,"pgscan_kswapd %u",&k);
        sscanf(line,"pgscan_direct %u",&direct);
        sscanf(line,"nr_free_pages %u",&free_pages);
        sscanf(line,"nr_inactive_file %u",&inactive);
    }
    OK(!fclose(f));
    printf("CACHE %u %u %u %u %u\n",kib,k,direct,free_pages,inactive);
}
