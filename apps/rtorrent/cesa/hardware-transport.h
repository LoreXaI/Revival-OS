#include <fcntl.h>

#include "revival-af-alg-sha1.h"

static int revival_cesa_open() {
  int transform = af_alg_sha1_open("mv-sha1");
  if (transform >= 0 && fcntl(transform, F_SETFD, FD_CLOEXEC) < 0) {
    close(transform);
    return -1;
  }
  return transform;
}

static int revival_cesa_accept(int transform) {
  return accept4(transform, nullptr, nullptr, SOCK_CLOEXEC);
}
