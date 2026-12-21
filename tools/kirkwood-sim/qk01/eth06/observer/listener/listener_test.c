#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
#include "listener.h"
#include <assert.h>
#include <fcntl.h>
#include <stdlib.h>
#include <unistd.h>

/* Test-only caller. A working directory with a synthetic tree is mandatory. */
int main(int argc, char **argv)
{
    assert(argc==6);
    int root=open("fixture",O_NOFOLLOW|O_DIRECTORY|O_RDONLY);
    assert(root>=0);
    int marker=openat(root,".synthetic-listener",O_NOFOLLOW|O_RDONLY);
    assert(marker>=0 && close(marker)==0);
    struct listener_config c={argv[1],argv[2],argv[3],argv[4],
                             (unsigned)strtoul(argv[5],NULL,10)};
    assert(listener_check(-1,&c)==LISTENER_FAIL);
    assert(listener_check(root,NULL)==LISTENER_FAIL);
    enum listener_result result=listener_check(root,&c);
    assert(result==listener_check(root,&c));
    assert(close(root)==0);
    return result;
}
