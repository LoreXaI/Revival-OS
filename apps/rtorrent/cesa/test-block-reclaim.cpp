#include <cassert>
#include <netinet/in.h>

#include "torrent/data/block_list.h"
#include "torrent/peer/peer_info.h"

int main() {
    sockaddr_in address{};
    address.sin_family = AF_INET;
    address.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    torrent::PeerInfo peer(reinterpret_cast<sockaddr*>(&address));
    assert(peer.connection() == nullptr);
    for (unsigned attempt = 0; attempt < 1000; ++attempt) {
        {
            torrent::BlockList list(torrent::Piece(0, 0, 16384), 16384);
            assert(list[0].insert(&peer));
            assert(peer.transfer_counter() == 1);
        }
        assert(peer.transfer_counter() == 0);
    }
}
