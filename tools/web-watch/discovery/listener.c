/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Guest-only listener fixtures without an application protocol. */
#include <arpa/inet.h>
#include <signal.h>
#include <unistd.h>
#include <string.h>
int main(int argc, char **argv)
{
    if (getppid()!=1 || argc!=3) return 1;
    if (strcmp(argv[1],"idle")) {
        int web=!strcmp(argv[1],"web");
        if (web && (setgid(1002) || setuid(1002))) return 2;
        struct sockaddr_in addr = {.sin_family=AF_INET,.sin_port=htons(web ? 8443 : 445)};
        int fd=socket(AF_INET,SOCK_STREAM,0);
        if (fd<0 || inet_pton(AF_INET,argv[2],&addr.sin_addr)!=1 ||
            bind(fd,(struct sockaddr *)&addr,sizeof(addr)) || listen(fd,1)) return 3;
        if (!web) {
            /* The last entry of the C-locale glob 0..20 is fd 9. */
            if (dup2(fd,9)<0) return 4;
            for (int i=3;i<=20;i++) if (i!=9 && dup2(0,i)<0) return 5;
        }
    }
    signal(SIGHUP,SIG_IGN);
    for (;;) pause();
}
