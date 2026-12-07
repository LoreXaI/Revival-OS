// Compiled only into the separately named CPU test library.
#include <cerrno>
#include <cstdlib>
#include <cstring>
#include <sys/socket.h>

static thread_local unsigned int fixture_operations;
static thread_local unsigned int fixture_fragments;

static bool fixture_fault(const char* expected) {
  const char* fault = std::getenv("REVIVAL_TEST_CESA_FAULT");
  return fault && std::strcmp(expected, fault) == 0;
}

static ssize_t fixture_send(int socket, const void* data, size_t length, int flags) {
  ++fixture_fragments;
  if (fixture_operations == 1) {
    if (fixture_fragments == 2 && fixture_fault("short-input"))
      return send(socket, data, length - 1, flags);
    if ((fixture_fragments == 2 && fixture_fault("send-error")) ||
        ((flags & MSG_MORE) == 0 && fixture_fault("final-error"))) {
      errno = EIO;
      return -1;
    }
  }
  return send(socket, data, length, flags);
}

static ssize_t fixture_recv(int socket, void* output, size_t length, int flags) {
  if (fixture_operations == 1 && fixture_fault("read-error")) {
    errno = EIO;
    return -1;
  }
  ssize_t result = recv(socket, output, length, flags);
  if (fixture_operations == 1 && result > 0) {
    if (fixture_fault("short-output"))
      return result - 1;
    if (fixture_fault("wrong-digest"))
      static_cast<unsigned char*>(output)[0] ^= 1;
  }
  return result;
}

#define send fixture_send
#define recv fixture_recv
#include "revival-af-alg-sha1.h"
#undef recv
#undef send

static int revival_cesa_open() {
  return af_alg_sha1_open(fixture_fault("bind-error") ? "revival-test-sha1-absent" : "sha1-lib");
}

static int revival_cesa_accept(int transform) {
  ++fixture_operations;
  fixture_fragments = 0;
  if (fixture_operations == 1 && fixture_fault("accept-error")) {
    errno = EIO;
    return -1;
  }
  return accept4(transform, nullptr, nullptr, SOCK_CLOEXEC);
}
