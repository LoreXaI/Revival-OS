/* Same aligned equality loop as RAID1-OPT-01 LDMIA (11f62d7).
 * Private ARM926 client. No change in server or kernel. */
static __attribute__((noinline)) int different(const void *a,const void *b,unsigned len)
{
    if (!len || len%16 || (((uintptr_t)a | (uintptr_t)b)&3))
        return memcmp(a,b,len)!=0;
    asm volatile("1: ldmia %[a]!, {r3-r6}\n\t"
                 "ldmia %[b]!, {r7-r9, ip}\n\t"
                 "cmp r3, r7\n\t"
                 "cmpeq r4, r8\n\t"
                 "cmpeq r5, r9\n\t"
                 "cmpeq r6, ip\n\t"
                 "bne 2f\n\t"
                 "subs %[n], %[n], #16\n\t"
                 "bne 1b\n"
                 "2:"
                 : [a] "+&r" (a), [b] "+&r" (b), [n] "+&r" (len)
                 :
                 : "r3","r4","r5","r6","r7","r8","r9","ip","cc","memory");
    return len != 0;
}
static void selftest(void)
{
    memset(buf,0,DOSE);
    memset(ref,0,DOSE);
    if(different(buf,ref,DOSE)) fail("oracle positive");
    for(unsigned i=0;i<4096;i++) {
        buf[i]=1;
        if(!different(buf,ref,4096)) fail("oracle byte");
        buf[i]=0;
    }
    buf[DOSE-1]=1;
    if(!different(buf,ref,DOSE) || !different(buf+1,ref+1,DOSE-1)) fail("oracle end");
    puts("ORACLE-OK");
}
