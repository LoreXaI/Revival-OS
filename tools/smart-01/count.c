/* Separate witness only. Never loaded on the bench or in timed calls. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <regex.h>
#include <string.h>
#include <stdio.h>
#include <stdlib.h>
static unsigned compiles, searches, versions;
int regcomp(regex_t *r,const char *s,int f)
{
    static int (*next)(regex_t *,const char *,int);
    if (!next) next=dlsym(RTLD_NEXT,"regcomp");
    if (!next) abort();
    compiles++; if (s[0]=='^' && s[1]=='V' && !strncmp(s,"^VERSION:",9)) versions++;
    return next(r,s,f);
}
int regexec(const regex_t *r,const char *s,size_t n,regmatch_t m[n],int f)
{
    static int (*next)(const regex_t *,const char *,size_t,regmatch_t *,int);
    if (!next) next=dlsym(RTLD_NEXT,"regexec");
    if (!next) abort();
    searches++;
    return next(r,s,n,m,f);
}
__attribute__((destructor)) static void report(void)
{
    fprintf(stderr,"REGEX %u %u %u\n",compiles,searches,versions);
}
