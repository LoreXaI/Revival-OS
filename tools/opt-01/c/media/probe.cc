#include "config.h"
#include "data/chunk.h"
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <stdint.h>
#include <sys/mman.h>
#include <string.h>
using namespace torrent;
static constexpr unsigned P = 4096, N = 260;
static char *base[2];
static unsigned pages[2];
static volatile sig_atomic_t touched[2][N];
static void fault(int, siginfo_t *si, void *) {
  uintptr_t a = reinterpret_cast<uintptr_t>(si->si_addr);
  for(unsigned i=0; i!=2; ++i) {
    uintptr_t b = reinterpret_cast<uintptr_t>(base[i]);
    if(base[i] && a>=b && a<b+P*pages[i]) {
      unsigned n=(a-b)/P;
      if(touched[i][n] || mprotect(base[i]+n*P,P,PROT_READ)) _exit(71);
      touched[i][n]=1;
      return;
    }
  }
  _exit(72);
}
static void run(const char *label, unsigned start, unsigned length, unsigned off, unsigned split, bool advise, bool fixed) {
  Chunk c;
  const unsigned size=256*P;
  unsigned cnt = split ? 2 : 1, total=0, expected=0, observed=0;
  unsigned lo[2],hi[2],used[2];
  for(unsigned i=0; i!=cnt; ++i){
    unsigned size_i=split ? (i?size-split:split):size;
    unsigned skew=i?13:off;
    used[i]=(size_i+skew+P-1)/P;
    pages[i]=used[i];
    base[i]=(char*)mmap(nullptr,P*used[i],PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
    if(base[i]==MAP_FAILED) abort();
    memset(base[i],0x57,P*used[i]);
    if(mprotect(base[i],P*used[i],PROT_NONE)) abort();
    for(unsigned n=0;n<N;++n)touched[i][n]=0;
    c.push_back(ChunkPart::MAPPED_MMAP,MemoryChunk(base[i],base[i]+skew,base[i]+skew+size_i,PROT_READ,MAP_PRIVATE));
    unsigned x=std::max(start,total),y=std::min(total+size_i,start+length);
    lo[i]=hi[i]=N;
    if(x<y && !advise){lo[i]=(skew+x-total)/P;hi[i]=(skew+y-total-1)/P;}
    total+=size_i;
  }
  c.preload(start,length,advise);
  for(unsigned i=0; i!=cnt; ++i){
    if(mprotect(base[i],P*used[i],PROT_READ)) abort();
    for(unsigned n=0;n<used[i];++n){
      bool wanted=n>=lo[i] && n<=hi[i];
      bool historical=(n==lo[i]||n==hi[i]);
      expected+=wanted; observed+=touched[i][n];
      if(touched[i][n]!=(fixed?wanted:historical)) {
        fprintf(stderr,"%s part %u page %u actual %d expected %d\n",label,i,n,touched[i][n],fixed?wanted:historical);
        exit(3);
      }
    }
    for(unsigned n=0;n<P*used[i];++n) if(base[i][n]!=0x57) abort();
    base[i]=nullptr;
  }
  printf("%s %u %u\n",label,observed,expected);
}
int main(int argc,char **){
  if(getpagesize()!=P) return 4;
  struct sigaction sa={};
  sa.sa_sigaction=fault;
  sa.sa_flags=SA_SIGINFO;
  sigemptyset(&sa.sa_mask);
  if(sigaction(SIGSEGV,&sa,nullptr)) return 5;
  bool f=argc>1;
  run("empty",0,0,0,0,false,f);
  run("first",0,1,0,0,false,f);
  run("last",P*256-1,1,0,0,false,f);
  run("boundary",P-1,2,0,0,false,f);
  run("short",2,4*P-2,0,0,false,f);
  run("tail",P*249,10*P,0,0,false,f);
  run("aligned",0,256*P,0,0,false,f);
  run("misaligned",0,256*P,47,0,false,f);
  run("split",0,256*P,3,111*P+543,false,f);
  run("split-left",4,15*P,3,111*P+543,false,f);
  run("split-right",180*P,8*P,3,111*P+543,false,f);
  run("split-cross",108*P,10*P,3,111*P+543,false,f);
  run("advice",0,256*P,0,0,true,f);
}
