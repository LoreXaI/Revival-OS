#ifndef REVIVAL_CESA_PIECE_H
#define REVIVAL_CESA_PIECE_H

#include <cstdio>
#include <cstdlib>
#include <cstring>

#include "revival-cesa-transport.h"
#include "revival-cesa-sha1-stream.h"

namespace torrent {

// Owned by the disk thread. The queue retains the mapped piece until it
// receives the complete digest. The original software cursor is untouched.
class RevivalCesaPiece {
public:
  ~RevivalCesaPiece() {
    if (m_transform >= 0)
      close(m_transform);
    if (m_stats)
      std::fprintf(stderr, "revival-cesa attempts=%lu successes=%lu software_fallback=%lu software_small=%lu unavailable=%lu mismatches=%lu\n",
                   m_attempts, m_successes, m_fallback, m_small, m_unavailable, m_mismatches);
  }

  bool verify() const { return m_verify; }
  void mismatch() { ++m_mismatches; }

  bool digest(Chunk* chunk, char* output) {
    if (!m_enabled)
      return false;
    if (chunk->chunk_size() < 64 * 1024) {
      ++m_small;
      return false;
    }
    if (!m_opened) {
      m_opened = true;
      m_transform = revival_cesa_open();
    }
    if (m_transform < 0) {
      ++m_unavailable;
      ++m_fallback;
      return false;
    }

    ++m_attempts;
    int operation = revival_cesa_accept(m_transform);
    if (operation < 0) {
      ++m_fallback;
      return false;
    }

    revival_cesa_sha1_stream stream;
    bool sent = revival_cesa_sha1_start(operation, &stream, chunk->chunk_size()) == 0;
    for (Chunk::iterator part = chunk->begin(); sent && part != chunk->end(); ++part)
      sent = revival_cesa_sha1_push(operation, &stream, part->chunk().begin(), part->size()) == 0;
    unsigned char digest[SHA1_BYTES];
    bool complete = sent && stream.remaining == 0 && af_alg_sha1_receive(operation, digest) == 0;
    close(operation);
    if (!complete) {
      ++m_fallback;
      return false;
    }

    std::memcpy(output, digest, sizeof(digest));
    ++m_successes;
    return true;
  }

private:
  static bool enabled(const char* key) {
    const char* value = std::getenv(key);
    return value && std::strcmp(value, "1") == 0;
  }

  const bool m_enabled = enabled("REVIVAL_LIBTORRENT_CESA");
  const bool m_stats = enabled("REVIVAL_LIBTORRENT_CESA_STATS");
  const bool m_verify = enabled("REVIVAL_LIBTORRENT_CESA_VERIFY");
  bool m_opened = false;
  int m_transform = -1;
  unsigned long m_attempts = 0, m_successes = 0, m_fallback = 0, m_small = 0, m_unavailable = 0, m_mismatches = 0;
};

} // namespace torrent

#endif
