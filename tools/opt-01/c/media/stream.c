// SPDX-License-Identifier: GPL-3.0-or-later
#define _GNU_SOURCE
#define _FILE_OFFSET_BITS 64
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/sendfile.h>
#include <sys/socket.h>
#include <sys/wait.h>
#include <signal.h>
#include <assert.h>

#define MAX_BUFFER_SIZE 2147483647
#define MIN_BUFFER_SIZE 65536
#define HAVE_SENDFILE 1
#define DPRINTF(...) ((void)0)
enum { M=1<<20 };
struct upnphttp { struct { int fd; } ev; };
static int calls, hints, fallback, stop, advised_at;
static off_t actual;
static int hint(int fd,off_t off,off_t len,int advice) {
  ++hints;
  advised_at=actual;
  assert(advice==POSIX_FADV_SEQUENTIAL && actual==M);
  return posix_fadvise(fd,off,len,advice);
}
static int sys_sendfile(int out, int in, off_t *at, off_t count) {
  ++calls;
  if(fallback){errno=EINVAL;return -1;}
  if(stop && *at>=stop){errno=EPIPE;return -1;}
  if(stop && *at+count>stop)count=stop-*at;
  ssize_t n=sendfile(out,in,at,count);
  if(n>0)actual+=n;
  return n;
}
#define posix_fadvise hint
#include "loops.h"
#undef posix_fadvise
static unsigned char byte(unsigned i){return (unsigned char)((i*71u)^(i>>12));}
static void check(int fd,int begin,int len){
  unsigned char buf[16384];
  for(int i=0;i<len;){
    ssize_t n=read(fd,buf,sizeof(buf));
    assert(n>0 && n<=len-i);
    for(int j=0;j<n;++j)assert(buf[j]==byte(begin+i+j));
    i+=n;
  }
}
static void run(const char *label,int exp,int start,int len,int eligible,int cut,int fallback_io) {
  int pair[2];assert(!socketpair(AF_UNIX,SOCK_STREAM,0,pair));
  int fd=open("media.bin",O_RDONLY);assert(fd>=0);
  calls=hints=advised_at=actual=0;fallback=fallback_io;stop=cut;
  int dose=cut?cut:len;
  pid_t consumer=fork();assert(consumer>=0);
  if(!consumer){
    close(pair[0]);close(fd);check(pair[1],start,dose);
    unsigned char b;assert(read(pair[1],&b,1)==0);_exit(0);
  }
  pid_t scanner=fork();assert(scanner>=0);
  if(!scanner){
    close(pair[0]);close(pair[1]);close(fd);
    int s=open("scanner.bin",O_RDONLY);assert(s>=0);
    check(s,0,4*M);_exit(0);
  }
  close(pair[1]);struct upnphttp h={{pair[0]}};
  if(exp)send_file(&h,fd,start,start+len-1,eligible);
  else send_ref(&h,fd,start,start+len-1);
  close(pair[0]);close(fd);int status;
  assert(waitpid(consumer,&status,0)==consumer && status==0);
  assert(waitpid(scanner,&status,0)==scanner && status==0);
  assert(hints==(exp&&eligible&&dose>=M&&!fallback_io));
  printf("%s %d %d %d %d %d\n",label,exp,dose,calls,hints,advised_at);
}
int main(void){
  alarm(18);
  for(unsigned i=0;i<2;++i){
    int fd=open(i?"scanner.bin":"media.bin",O_CREAT|O_EXCL|O_WRONLY,0600);
    assert(fd>=0);
    unsigned char buf[16384];
    for(int j=0;j<4*M;j+=sizeof(buf)){
      for(unsigned k=0;k<sizeof(buf);++k)buf[k]=byte(j+k);
      assert(write(fd,buf,sizeof(buf))==sizeof(buf));
    }
    close(fd);
  }
  for(int i=0;i<2;i++){
    run("video",i,0,4*M,1,0,0);
    run("range",i,0,3*M,0,0,0);
    run("seek",i,123,3*M,0,0,0);
    run("caption",i,0,3*M,0,0,0);
    run("short",i,0,M-1,0,0,0);
    run("stop4K",i,0,4*M,1,4096,0);
    run("stop1M",i,0,4*M,1,M,0);
    run("fallback",i,0,4*M,1,0,1);
  }
  assert(!unlink("scanner.bin")&&!unlink("media.bin"));
}
