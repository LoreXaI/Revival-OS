// Narrow local broker for the managed rTorrent instance.
#ifndef _FILE_OFFSET_BITS
#define _FILE_OFFSET_BITS 64
#endif

#include <jansson.h>
#include <torrent/object.h>
#include <torrent/object_stream.h>
#include <xmlrpc-c/base.h>
#include "../../../buildroot/full-system/storage-protection/admission.h"

#include "../cesa/created-files.h"
#include <map>
#include <algorithm>
#include <cerrno>
#include <charconv>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <dirent.h>
#include <memory>
#include <exception>
#include <grp.h>
#include <initializer_list>
#include <iterator>
#include <limits>
#include <fcntl.h>
#include <set>
#include <sstream>
#include <string>
#include <string_view>
#include <sys/file.h>
#include <sys/inotify.h>
#include <sys/socket.h>
#include <sys/prctl.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <sys/un.h>
#include <thread>
#include <unistd.h>
#include <vector>

#ifndef CONTROL_UID
#define CONTROL_UID 0
#endif
#ifndef PEER_UID
#define PEER_UID 1000
#endif
#ifndef PEER_GID
#define PEER_GID 1000
#endif
#ifndef SOCKET_PATH
#define SOCKET_PATH "/run/revival-rtorrent/control/scgi.sock"
#endif
#ifndef JAIL_ROOT
#define JAIL_ROOT "/run/revival-rtorrent/jail"
#endif
#ifndef DOWNLOAD_ROOT
#define DOWNLOAD_ROOT "/srv/revival/data"
#endif

namespace {
static_assert(sizeof(off_t) >= 8, "Torrent paths require large-file support");

constexpr size_t uploadLimit = 8 * 1024 * 1024;
constexpr size_t rpcLimit = 1024 * 1024;
constexpr size_t jsonLimit = 7900;
constexpr int pageSize = 32;
constexpr int importReceiveSeconds = 12;
// One CLI invocation processes exactly one request, including nested RPCs.
struct StorageChanged {};
revival_ticket acquisition{};

bool requiresPermit(std::string_view action) {
    return action == "add" || action == "add-file" || action == "prepare-magnet" ||
           action == "apply-magnet" || action == "resume" || action == "recheck";
}

void beforeDispatch(std::string_view method) {
    if ((method == "load.verbose" || method == "load.start_verbose" || method == "d.start" ||
         method == "d.check_hash" || method == "revival.verify_only.recheck") &&
        !revival_revalidate(&acquisition)) throw StorageChanged{};
}


struct Invalid {};
struct Offline {};
struct Rejected {};
struct Unsupported {};
struct Destination {};
struct NoTracker {};
struct Duplicate { std::string hash; };
struct NotLoaded { std::string hash; };
struct Collision { std::string hash; };
struct Protected { std::string hash; };
struct VerificationPending {};
struct ImportReview {};
struct Busy {};
struct ExistingFiles {};

struct JsonDelete {
    void operator()(json_t* value) const { json_decref(value); }
};
struct ValueDelete {
    void operator()(xmlrpc_value* value) const { if (value) xmlrpc_DECREF(value); }
};
using Json = std::unique_ptr<json_t, JsonDelete>;
using Value = std::unique_ptr<xmlrpc_value, ValueDelete>;
using Block = std::unique_ptr<xmlrpc_mem_block, decltype(&xmlrpc_mem_block_free)>;

struct Socket {
    int fd = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0);
    ~Socket() { if (fd >= 0) close(fd); }
};

std::string readInput(size_t limit) {
    std::string input;
    char buffer[4096];
    size_t count;
    while ((count = fread(buffer, 1, sizeof(buffer), stdin)) != 0) {
        if (count > limit - input.size()) throw Invalid{};
        input.append(buffer, count);
    }
    if (ferror(stdin) || input.empty()) throw Invalid{};
    return input;
}

std::string sendScgi(const char* data, size_t size, int receiveSeconds, const char* method) {
    struct stat path{};
    if (lstat(SOCKET_PATH, &path) || !S_ISSOCK(path.st_mode) ||
        path.st_uid != PEER_UID || (path.st_mode & 077)) throw Offline{};

    Socket connection;
    if (connection.fd < 0) throw Offline{};
    sockaddr_un address{};
    address.sun_family = AF_UNIX;
    static_assert(sizeof(SOCKET_PATH) <= sizeof(address.sun_path));
    memcpy(address.sun_path, SOCKET_PATH, sizeof(SOCKET_PATH));
    const timeval sendTimeout{3, 0};
    const timeval receiveTimeout{receiveSeconds, 0};
    if (setsockopt(connection.fd, SOL_SOCKET, SO_SNDTIMEO, &sendTimeout, sizeof(sendTimeout)) ||
        setsockopt(connection.fd, SOL_SOCKET, SO_RCVTIMEO, &receiveTimeout, sizeof(receiveTimeout)) ||
        connect(connection.fd, reinterpret_cast<sockaddr*>(&address), sizeof(address))) throw Offline{};
    ucred peer{};
    socklen_t peerSize = sizeof(peer);
    if (getsockopt(connection.fd, SOL_SOCKET, SO_PEERCRED, &peer, &peerSize) ||
        peerSize != sizeof(peer) || peer.uid != PEER_UID) throw Offline{};

    std::string headers("CONTENT_LENGTH", 15);
    headers += std::to_string(size);
    headers.append("\0SCGI\0" "1\0", 8);
    std::string frame = std::to_string(headers.size()) + ":" + headers + ",";
    frame.append(data, size);
    // Keep teardown, stop and compensation commands available after a veto.
    // Once the first byte is sent, SCGI provides no revocation guarantee.
    beforeDispatch(method);
    for (size_t offset = 0; offset < frame.size();) {
        ssize_t sent = send(connection.fd, frame.data() + offset, frame.size() - offset, MSG_NOSIGNAL);
        if (sent <= 0) throw Offline{};
        offset += static_cast<size_t>(sent);
    }

    std::string reply;
    char buffer[4096];
    ssize_t count;
    while ((count = recv(connection.fd, buffer, sizeof(buffer), 0)) > 0) {
        if (static_cast<size_t>(count) > rpcLimit - reply.size()) throw Rejected{};
        reply.append(buffer, static_cast<size_t>(count));
    }
    if (count < 0 || reply.compare(0, 16, "Status: 200 OK\r\n") != 0) throw Rejected{};
    const auto body = reply.find("\r\n\r\n");
    const auto header = reply.find("\r\nContent-Length: ");
    if (body == std::string::npos || header == std::string::npos || header >= body) throw Rejected{};
    const auto offset = header + 18;
    const auto length = std::to_string(reply.size() - body - 4);
    if (reply.compare(offset, length.size() + 2, length + "\r\n")) throw Rejected{};
    return reply.substr(body + 4);
}

class Rpc {
    xmlrpc_env env{};
    const int receiveSeconds;
    void check() const { if (env.fault_occurred) throw Rejected{}; }
public:
    explicit Rpc(int seconds = 3) : receiveSeconds(seconds) { xmlrpc_env_init(&env); }
    ~Rpc() { xmlrpc_env_clean(&env); }
    Value array() { Value value(xmlrpc_array_new(&env)); check(); return value; }
    void append(xmlrpc_value* list, Value value) {
        check();
        xmlrpc_array_append_item(&env, list, value.get());
        check();
    }
    void string(xmlrpc_value* list, std::string_view value) {
        append(list, Value(xmlrpc_string_new_lp(&env, value.size(), value.data())));
    }
    void integer(xmlrpc_value* list, int value) { append(list, Value(xmlrpc_int_new(&env, value))); }
    void binary(xmlrpc_value* list, const std::string& value) {
        append(list, Value(xmlrpc_base64_new(&env, value.size(),
            reinterpret_cast<const unsigned char*>(value.data()))));
    }
    void addCall(xmlrpc_value* list, const char* method, xmlrpc_value* args) {
        Value call(xmlrpc_struct_new(&env));
        Value name(xmlrpc_string_new(&env, method));
        check();
        xmlrpc_struct_set_value(&env, call.get(), "methodName", name.get());
        check();
        xmlrpc_struct_set_value(&env, call.get(), "params", args);
        append(list, std::move(call));
    }
    Value call(const char* method, xmlrpc_value* args, bool allowMissing = false) {
        Block xml(xmlrpc_mem_block_new(&env, 0), xmlrpc_mem_block_free);
        check();
        xmlrpc_serialize_call(&env, xml.get(), method, args);
        check();
        const auto reply = sendScgi(static_cast<const char*>(xmlrpc_mem_block_contents(xml.get())),
                                    xmlrpc_mem_block_size(xml.get()), receiveSeconds, method);
        Value response(xmlrpc_parse_response(&env, reply.data(), reply.size()));
        if (allowMissing && env.fault_occurred && env.fault_code == XMLRPC_TYPE_ERROR &&
            !strcmp(env.fault_string, "Could not find info-hash.")) return {};
        check();
        return response;
    }
    Value member(xmlrpc_value* record, const char* key) {
        xmlrpc_value* result = nullptr;
        xmlrpc_struct_find_value(&env, record, key, &result);
        Value value(result);
        check();
        return value;
    }
    Value item(xmlrpc_value* row, unsigned i) {
        xmlrpc_value* result = nullptr;
        xmlrpc_array_read_item(&env, row, i, &result);
        Value value(result);
        check();
        return value;
    }
    int count(xmlrpc_value* rows) {
        const int result = xmlrpc_array_size(&env, rows);
        check();
        return result;
    }
    int64_t number(xmlrpc_value* value) {
        if (xmlrpc_value_type(value) == XMLRPC_TYPE_I8) {
            xmlrpc_int64 result;
            xmlrpc_read_i8(&env, value, &result);
            check();
            return result;
        }
        int result;
        xmlrpc_read_int(&env, value, &result);
        check();
        return result;
    }
    std::string text(xmlrpc_value* value) {
        size_t length = 0;
        const char* result = nullptr;
        xmlrpc_read_string_lp(&env, value, &length, &result);
        std::unique_ptr<char, decltype(&std::free)> cleanup(const_cast<char*>(result), std::free);
        check();
        return std::string(result, length);
    }
};

std::string field(json_t* value) {
    if (!json_is_string(value)) throw Invalid{};
    return {json_string_value(value), json_string_length(value)};
}

bool hashValid(std::string_view value) {
    return value.size() == 40 && value.find_first_not_of("0123456789abcdefABCDEF") == value.npos;
}

std::string hexHash(std::string_view value) {
    if (value.size() != 20) throw Rejected{};
    constexpr char digits[] = "0123456789ABCDEF";
    std::string hash;
    for (unsigned char byte : value) {
        hash += digits[byte >> 4];
        hash += digits[byte & 15];
    }
    return hash;
}

std::string upperHex(std::string_view value) {
    std::string hash(value);
    for (char& digit : hash)
        if (digit >= 'a' && digit <= 'f') digit -= 'a' - 'A';
    return hash;
}

std::string percentDecode(std::string_view value) {
    std::string decoded;
    while (!value.empty()) {
        if (value.front() != '%') {
            decoded += value.front();
            value.remove_prefix(1);
            continue;
        }
        unsigned byte = 0;
        if (value.size() < 3) throw Invalid{};
        const auto end = value.data() + 3;
        const auto conversion = std::from_chars(value.data() + 1, end, byte, 16);
        if (conversion.ec != std::errc{} || conversion.ptr != end) throw Invalid{};
        decoded += static_cast<char>(byte);
        value.remove_prefix(3);
    }
    return decoded;
}

std::string magnetHash(std::string_view value) {
    if (hashValid(value)) return upperHex(value);
    if (value.size() == 20) return hexHash(value); // Percent-encoded BTIH bytes.
    if (value.size() != 32) throw Invalid{};
    constexpr std::string_view digits = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
    std::string bytes;
    unsigned buffer = 0;
    unsigned bits = 0;
    for (char digit : value) {
        if (digit >= 'a' && digit <= 'z') digit -= 'a' - 'A';
        const size_t index = digits.find(digit);
        if (index == digits.npos) throw Invalid{};
        buffer = (buffer << 5) | static_cast<unsigned>(index);
        bits += 5;
        if (bits >= 8) {
            bits -= 8;
            bytes += static_cast<char>((buffer >> bits) & 255);
        }
    }
    return hexHash(bytes);
}

struct TorrentIdentity {
    std::string hash;
    bool hasTracker = false;
    bool privateTorrent = false;
};

TorrentIdentity normalizeMagnet(std::string& magnet) {
    std::string_view value = magnet;
    if (value.size() > 2048 || value.substr(0, 8) != "magnet:?" ||
        std::any_of(value.begin(), value.end(), [](unsigned char ch) { return ch < 33 || ch > 126; }))
        throw Invalid{};
    value.remove_prefix(8);
    TorrentIdentity result;
    std::string parameters;
    bool v2 = false;
    while (!value.empty()) {
        const auto end = value.find('&');
        const auto part = value.substr(0, end);
        const auto equals = part.find('=');
        if (equals == 0 || equals == part.npos) throw Invalid{};
        const auto key = part.substr(0, equals);
        const auto contents = percentDecode(part.substr(equals + 1));
        if (key == "xt") {
            const std::string_view topic(contents);
            if (topic.substr(0, 9) == "urn:btih:") {
                const auto hash = magnetHash(topic.substr(9));
                if (!result.hash.empty() && result.hash != hash) throw Invalid{};
                result.hash = hash;
            } else if (topic.substr(0, 9) == "urn:btmh:") {
                v2 = true;
            }
        } else {
            if (contents.find('\0') != contents.npos) throw Invalid{};
            if (key == "tr" && !contents.empty()) result.hasTracker = true;
            parameters += '&';
            parameters += part;
        }
        if (end == value.npos) break;
        value.remove_prefix(end + 1);
    }
    if (result.hash.empty()) {
        if (v2) throw Unsupported{};
        throw Invalid{};
    }
    // libTorrent 0.13 interprets every xt as BTIH. Keep only the v1 topic.
    magnet = "magnet:?xt=urn:btih:" + result.hash + parameters;
    return result;
}

bool pathComponent(const torrent::Object& field) {
    if (!field.is_string()) return false;
    const auto& name = field.as_string();
    return !name.empty() && name != "." && name != ".." &&
        name.find('/') == name.npos && name.find('\\') == name.npos &&
        name.find('\0') == name.npos;
}

bool pathList(const torrent::Object& path) {
    if (!path.is_list() || path.as_list().empty()) return false;
    for (const auto& component : path.as_list()) {
        if (!pathComponent(component)) return false;
    }
    return true;
}

struct TorrentMetadata {
    TorrentIdentity identity;
    std::string name;
    std::vector<std::string> files;
    int64_t bytes = 0;
    int64_t padding = 0;
    bool multi = false;
};

std::string joinPath(const torrent::Object& path) {
    std::string result;
    for (const auto& component : path.as_list()) {
        if (!result.empty()) result += '/';
        result += component.as_string();
    }
    return result;
}

TorrentMetadata validateTorrent(const torrent::Object& root, bool session = false) {
    try {
        if (!root.is_map() || !root.has_key_map("info")) throw Invalid{};
        for (const auto* key : {"rtorrent", "rtorrent_meta_download", "libtorrent", "magnet-uri",
                                "libtorrent_resume", "fast_resume"}) {
            if (!session && root.has_key(key)) throw Invalid{};
        }
        const auto& info = root.get_key("info");
        if (info.has_key_value("meta version") && info.get_key_value("meta version") == 2 &&
            !info.has_key_string("pieces")) throw Unsupported{};
        if ((info.flags() & torrent::Object::flag_unordered) || info.has_key("meta_download") ||
            !info.has_key("name") || !pathComponent(info.get_key("name")) ||
            !info.has_key_string("pieces") || !info.has_key_value("piece length"))
            throw Invalid{};
        for (const auto& [key, value] : info.as_map()) {
            if (key.compare(0, 5, "name.") == 0 && value.is_string() && !pathComponent(value))
                throw Invalid{};
        }
        // The managed launcher uses -n and has no encoding.add setting.
        // The native constructor therefore uses the plain name/path first,
        // or the first encoding-specific path when no plain path exists.
        TorrentMetadata metadata;
        metadata.name = info.get_key_string("name");
        auto& bytes = metadata.bytes;
        if (info.has_key_value("length") && !info.has_key("files")) {
            bytes = info.get_key_value("length");
            metadata.files.push_back(metadata.name);
        } else {
            if (!info.has_key_list("files") || info.has_key("length") || info.get_key_list("files").empty())
                throw Invalid{};
            metadata.multi = true;
            for (const auto& file : info.get_key_list("files")) {
                if (!file.is_map() || !file.has_key_value("length")) throw Invalid{};
                const auto length = file.get_key_value("length");
                if (length < 0 || length > std::numeric_limits<int64_t>::max() - bytes) throw Invalid{};
                bytes += length;
                const torrent::Object* path = nullptr;
                for (const auto& [key, value] : file.as_map()) {
                    if ((key == "path" || key.compare(0, 5, "path.") == 0) && value.is_list()) {
                        if (!pathList(value)) throw Invalid{};
                        if (!path || key == "path") path = &value;
                    }
                }
                if (!path) throw Invalid{};
                // attr=p represents virtual zero-filled pieces in this build.
                if (!file.has_key_string("attr") || file.get_key_string("attr").find('p') == std::string::npos)
                    metadata.files.push_back(joinPath(*path));
                else
                    metadata.padding += length;
            }
        }
        const auto piece = info.get_key_value("piece length");
        const auto hashes = info.get_key_string("pieces").size();
        if (bytes <= 0 || piece <= 1024 || piece > 512 * 1024 * 1024 || hashes % 20 ||
            static_cast<uint64_t>(bytes / piece + (bytes % piece != 0)) != hashes / 20) throw Invalid{};
        bool hasTracker = root.has_key_string("announce") && !root.get_key_string("announce").empty();
        if (root.has_key_list("announce-list")) {
            const auto& tiers = root.get_key_list("announce-list");
            if (std::any_of(tiers.begin(), tiers.end(), [](const auto& tier) { return tier.is_list(); })) {
                hasTracker = false;
                for (const auto& tier : tiers) {
                    if (!tier.is_list()) throw Invalid{};
                    for (const auto& tracker : tier.as_list()) {
                        if (!tracker.is_string()) throw Invalid{};
                        if (!tracker.as_string().empty()) hasTracker = true;
                    }
                }
            }
        }
        const bool privateTorrent = info.has_key_value("private") && info.get_key_value("private") != 0;
        // Use the same hash function as this libTorrent version's download_add().
        metadata.identity = {hexHash(torrent::object_sha1(&info)), hasTracker, privateTorrent};
        std::sort(metadata.files.begin(), metadata.files.end());
        if (std::adjacent_find(metadata.files.begin(), metadata.files.end()) != metadata.files.end())
            throw Invalid{};
        return metadata;
    } catch (const std::exception&) {
        throw Invalid{};
    }
}

TorrentMetadata validateTorrent(const std::string& input, bool session = false) {
    torrent::Object root;
    try {
        const char* end = input.data() + input.size();
        if (torrent::object_read_bencode_c(input.data(), end, &root) != end) throw Invalid{};
    } catch (const std::exception&) {
        throw Invalid{};
    }
    return validateTorrent(root, session);
}

enum class Type { Number, Text, Bool, Endpoint, HasMessage };
enum class Feature { Core, Incremental, Padding };
struct Column {
    const char* command;
    const char* key;
    Type type = Type::Number;
    Feature feature = Feature::Core;
};
using Columns = std::initializer_list<Column>;

bool enabledColumn(const Column& column, bool incremental, bool padding) {
    return column.feature == Feature::Core || (column.feature == Feature::Incremental && incremental) ||
           (column.feature == Feature::Padding && padding);
}

constexpr Columns torrentFields{
    {"d.hash=", "hash", Type::Text}, {"d.name=", "name", Type::Text},
    {"d.down.rate=", "download_bps"}, {"d.up.rate=", "upload_bps"},
    {"d.size_bytes=", "size_bytes"}, {"d.completed_bytes=", "done_bytes"},
    {"d.is_active=", "active", Type::Bool}, {"d.complete=", "complete", Type::Bool},
    {"d.priority=", "priority"}, {"d.is_hash_checking=", "checking", Type::Bool},
    {"d.directory=", "directory", Type::Text}, {"d.peers_connected=", "peers_connected"},
    {"d.peers_complete=", "peers_complete"}, {"d.ratio=", "ratio_milli"},
    {"d.up.total=", "uploaded_bytes"}, {"d.down.total=", "downloaded_bytes"},
    {"d.is_meta=", "metadata_pending", Type::Bool}, {"d.is_open=", "open", Type::Bool},
    {"d.state=", "started", Type::Bool}, {"d.message=", "has_message", Type::HasMessage},
    {"d.chunks_hashed=", "checked_chunks"}, {"d.size_chunks=", "total_chunks"},
    {"d.hashing=", "hash_stage"}, {"d.is_hash_checked=", "hash_checked", Type::Bool},
    {"d.hashing_failed=", "hash_failed", Type::Bool},
    {"d.revival_metadata_only=", "metadata_only", Type::Bool},
    {"d.custom=revival_completion", "completion_policy", Type::Text},
    {"d.revival_completion_mode=", "completion_mode", Type::Text, Feature::Incremental},
    {"d.revival_completion_fallback=", "completion_fallback", Type::Text, Feature::Incremental},
    {"d.revival_completion_bytes=", "completion_bytes", Type::Number, Feature::Incremental},
    {"d.revival_padding_bytes=", "padding_bytes", Type::Number, Feature::Padding},
    {"d.custom=revival_hold", "hold", Type::Text},
    {"d.custom=revival_replaces", "replaces", Type::Text},
    {"d.custom=revival_superseded", "superseded_by", Type::Text},
};
constexpr Columns peerFields{
    {"p.address=", "address", Type::Text}, {"p.port=", "port"},
    {"p.down_rate=", "download_bps"}, {"p.up_rate=", "upload_bps"},
    {"p.completed_percent=", "progress_percent"}, {"p.is_encrypted=", "encrypted", Type::Bool},
    {"p.client_version=", "client", Type::Text}, {"p.down_total=", "downloaded_bytes"},
    {"p.up_total=", "uploaded_bytes"}, {"p.is_incoming=", "incoming", Type::Bool},
};
constexpr Columns fileFields{
    {"f.path", "path", Type::Text}, {"f.size_bytes", "size_bytes"},
    {"f.completed_chunks", "completed_chunks"}, {"f.size_chunks", "size_chunks"},
    {"f.priority", "priority"},
    {"f.revival_padding", "padding", Type::Bool, Feature::Padding},
};
constexpr Columns trackerFields{
    {"t.url=", "endpoint", Type::Endpoint}, {"t.is_enabled=", "enabled", Type::Bool},
    {"t.is_busy=", "busy", Type::Bool}, {"t.group=", "group"},
    {"t.success_time_last=", "last_success"}, {"t.failed_time_last=", "last_failure"},
    {"t.scrape_complete=", "seeders"}, {"t.scrape_incomplete=", "leechers"},
    {"t.scrape_downloaded=", "downloaded"},
};

std::string trackerEndpoint(std::string_view url) {
    if (url == "dht://") return std::string(url);
    const auto scheme = url.find("://");
    if (scheme == url.npos) return {};
    const auto protocol = url.substr(0, scheme);
    if (protocol != "http" && protocol != "https" && protocol != "udp") return {};
    auto authority = url.substr(scheme + 3);
    authority = authority.substr(0, authority.find_first_of("/?#"));
    if (const auto credentials = authority.rfind('@'); credentials != authority.npos)
        authority.remove_prefix(credentials + 1);
    if (authority.empty() || authority.size() > 255 || authority.find_first_not_of(
        "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-.[]:") != authority.npos) return {};
    return std::string(url.substr(0, scheme + 3)) + std::string(authority);
}

int64_t rowNumber(Rpc& rpc, xmlrpc_value* row, unsigned index) {
    return std::max<int64_t>(0, rpc.number(rpc.item(row, index).get()));
}

bool isDownloadPath(const std::string& path) {
    return !path.compare(0, sizeof(DOWNLOAD_ROOT), DOWNLOAD_ROOT "/") &&
           path.size() > sizeof(DOWNLOAD_ROOT) && path.find('\0') == path.npos;
}

void summaryRuntime(json_t* summary) {
    Json destination, nodes;
    bool reuse = false, completion = false, incremental = false, padding = false;
    try {
        Rpc rpc;
        auto args = rpc.array();
        auto calls = rpc.array();
        auto noTarget = rpc.array();
        rpc.string(noTarget.get(), "");
        rpc.addCall(calls.get(), "directory.default", noTarget.get());
        rpc.addCall(calls.get(), "dht.statistics", noTarget.get());
        rpc.addCall(calls.get(), "revival.reuse.available", noTarget.get());
        rpc.addCall(calls.get(), "revival.completion.available", noTarget.get());
        rpc.addCall(calls.get(), "revival.incremental.available", noTarget.get());
        rpc.addCall(calls.get(), "revival.padding_sizes.available", noTarget.get());
        rpc.append(args.get(), std::move(calls));
        const auto replies = rpc.call("system.multicall", args.get());
        const auto directoryReply = rpc.item(replies.get(), 0);
        if (xmlrpc_value_type(directoryReply.get()) == XMLRPC_TYPE_ARRAY) {
            const auto directory = rpc.text(rpc.item(directoryReply.get(), 0).get());
            if (isDownloadPath(directory) && directory.size() <= 768)
                destination.reset(json_stringn(directory.data(), directory.size()));
        }
        const auto dhtReply = rpc.item(replies.get(), 1);
        if (xmlrpc_value_type(dhtReply.get()) == XMLRPC_TYPE_ARRAY) {
            const auto dht = rpc.item(dhtReply.get(), 0);
            const auto count = rpc.member(dht.get(), "nodes");
            if (count) nodes.reset(json_integer(std::max<int64_t>(0, rpc.number(count.get()))));
        }
        const auto capability = rpc.item(replies.get(), 2);
        if (xmlrpc_value_type(capability.get()) == XMLRPC_TYPE_ARRAY)
            reuse = rpc.number(rpc.item(capability.get(), 0).get()) == 1;
        const auto policies = rpc.item(replies.get(), 3);
        if (xmlrpc_value_type(policies.get()) == XMLRPC_TYPE_ARRAY)
            completion = rpc.number(rpc.item(policies.get(), 0).get()) == 1;
        const auto incrementalReply = rpc.item(replies.get(), 4);
        if (xmlrpc_value_type(incrementalReply.get()) == XMLRPC_TYPE_ARRAY)
            incremental = rpc.number(rpc.item(incrementalReply.get(), 0).get()) == 1;
        const auto paddingReply = rpc.item(replies.get(), 5);
        if (xmlrpc_value_type(paddingReply.get()) == XMLRPC_TYPE_ARRAY)
            padding = rpc.number(rpc.item(paddingReply.get(), 0).get()) == 1;
    } catch (const Offline&) {
        // An optional runtime field can be unknown during a service transition.
    } catch (const Rejected&) {
        // Older daemons may omit optional runtime capabilities.
    }
    json_object_set_new(summary, "destination", destination ? destination.release() : json_null());
    json_object_set_new(summary, "dht_nodes", nodes ? nodes.release() : json_null());
    if (reuse) {
        json_object_set_new(summary, "reuse_supported", json_true());
        json_object_set_new(summary, "reuse_magnet_supported", json_boolean(completion));
    }
    json_object_set_new(summary, "completion_policy_supported", json_boolean(completion));
    json_object_set_new(summary, "cleanup_supported", json_true());
    json_object_set_new(summary, "automatic_import_supported", json_boolean(reuse && completion));
    json_object_set_new(summary, "incremental_policy_supported", json_boolean(incremental));
    if (padding) json_object_set_new(summary, "padding_sizes_supported", json_true());
}

void addListTotals(Rpc& rpc, xmlrpc_value* rows, int count, json_t* summary) {
    constexpr unsigned indices[]{2, 3, 15, 14};
    int64_t totals[4]{};
    int active = 0;
    for (int i = 0; i < count; ++i) {
        const auto row = rpc.item(rows, i);
        for (size_t field = 0; field < std::size(indices); ++field) {
            const auto value = rowNumber(rpc, row.get(), indices[field]);
            totals[field] += std::min(value, std::numeric_limits<int64_t>::max() - totals[field]);
        }
        active += rowNumber(rpc, row.get(), 6) != 0;
    }
    Json counts(json_pack("{s:I,s:I,s:I,s:I,s:i,s:i}", "download_bps", totals[0], "upload_bps", totals[1],
                          "downloaded_bytes", totals[2], "uploaded_bytes", totals[3], "active", active, "total", count));
    json_object_update(summary, counts.get());
}

Json fromRows(Rpc& rpc, xmlrpc_value* rows, Columns columns, const char* key,
              const std::string& hash, int offset, int firstRow = 0, int total = -1,
              Json runtime = {}, bool padding = false) {
    Json items(json_array());
    size_t used = 0;
    const int count = firstRow + rpc.count(rows);
    if (total < 0) total = count;
    const int first = std::min(offset, count);
    const bool incremental = json_is_true(json_object_get(runtime.get(), "incremental_policy_supported"));
    std::set<std::string> completed;
    if (columns.begin() == torrentFields.begin()) {
        for (int i = 0; i < count; ++i) {
            const auto row = rpc.item(rows, i);
            const auto columnCount = rpc.count(row.get());
            if (rowNumber(rpc, row.get(), 7) &&
                rpc.text(rpc.item(row.get(), columnCount - 3).get()) != "verify")
                completed.insert(rpc.text(rpc.item(row.get(), 0).get()));
        }
    }
    for (int i = first; i < count && i - first < pageSize; ++i) {
        const auto row = rpc.item(rows, i - firstRow);
        Json entry(json_object());
        unsigned index = 0;
        for (const auto& column : columns) {
            if (!enabledColumn(column, incremental, padding)) continue;
            const auto value = rpc.item(row.get(), index++);
            Json item;
            switch (column.type) {
            case Type::Text:
            case Type::Endpoint: {
                auto text = rpc.text(value.get());
                if (column.type == Type::Endpoint) text = trackerEndpoint(text);
                if (text.size() <= 768) item.reset(json_stringn(text.data(), text.size()));
                break;
            }
            case Type::HasMessage: item.reset(json_boolean(!rpc.text(value.get()).empty())); break;
            case Type::Bool: item.reset(json_boolean(rpc.number(value.get()) != 0)); break;
            case Type::Number: item.reset(json_integer(std::max<int64_t>(0, rpc.number(value.get())))); break;
            }
            json_object_set_new(entry.get(), column.key, item ? item.release() : json_null());
        }
        if (columns.begin() == fileFields.begin() || columns.begin() == trackerFields.begin())
            json_object_set_new(entry.get(), "index", json_integer(i));
        if (columns.begin() == peerFields.begin())
            json_object_set_new(entry.get(), "seed", json_boolean(rowNumber(rpc, row.get(), 4) >= 100));
        if (columns.begin() == torrentFields.begin()) {
            if (padding) {
                const auto size = json_integer_value(json_object_get(entry.get(), "size_bytes"));
                const auto padded = json_integer_value(json_object_get(entry.get(), "padding_bytes"));
                if (!json_is_true(json_object_get(entry.get(), "metadata_pending")) && padded <= size)
                    json_object_set_new(entry.get(), "payload_bytes", json_integer(size - padded));
                else
                    json_object_del(entry.get(), "padding_bytes");
            }
            const auto* hold = json_string_value(json_object_get(entry.get(), "hold"));
            const std::string protection = hold ? hold : "";
            const bool verifyOnly = protection == "verify";
            const auto* superseded = json_string_value(json_object_get(entry.get(), "superseded_by"));
            const auto* policy = json_string_value(json_object_get(entry.get(), "completion_policy"));
            if (!policy || !*policy)
                json_object_set_new(entry.get(), "completion_policy", json_string("inherit"));
            else if (!incremental && std::string_view(policy) == "incremental")
                json_object_set_new(entry.get(), "completion_policy", json_string("full"));
            json_object_set_new(entry.get(), "protected_by", hashValid(protection) ?
                                json_string(protection.c_str()) : json_null());
            if ((!superseded || !*superseded) && completed.count(protection))
                json_object_set_new(entry.get(), "superseded_by", json_string(protection.c_str()));
            else if (!superseded || !*superseded)
                json_object_set_new(entry.get(), "superseded_by", json_null());
            const auto stage = json_integer_value(json_object_get(entry.get(), "hash_stage"));
            json_object_set_new(entry.get(), "check_phase", stage ?
                                json_string(stage == 2 ? "final" : "initial") : json_null());
            json_object_set_new(entry.get(), "verify_only", json_boolean(verifyOnly));
            json_object_set_new(entry.get(), "verification_ready",
                json_boolean(verifyOnly && stage == 0 &&
                             json_is_true(json_object_get(entry.get(), "hash_checked")) &&
                             !json_is_true(json_object_get(entry.get(), "hash_failed"))));
            for (const auto* key : {"hold", "replaces", "hash_stage", "hash_checked", "hash_failed"})
                json_object_del(entry.get(), key);
        }
        const auto length = json_dumpb(entry.get(), nullptr, 0, JSON_COMPACT);
        if (!length || used + length + 1 > jsonLimit) break;
        used += length + 1;
        json_array_append_new(items.get(), entry.release());
    }
    const auto next = first + static_cast<int>(json_array_size(items.get()));
    const bool truncated = next < total;
    Json result(json_pack("{s:o,s:b,s:o}", key, items.release(), "truncated", truncated,
                          "next_offset", truncated && next > first ? json_integer(next) : json_null()));
    if (runtime) {
        addListTotals(rpc, rows, count, runtime.get());
        json_object_set_new(result.get(), "summary", runtime.release());
    } else {
        json_object_set_new(result.get(), "hash", json_string(hash.c_str()));
    }
    return result;
}

bool daemonHasTorrent(const std::string& hash, int receiveSeconds = 3) {
    Rpc rpc(receiveSeconds);
    auto arguments = rpc.array();
    rpc.string(arguments.get(), hash);
    auto result = rpc.call("d.hash", arguments.get(), true);
    if (!result) return false;
    if (upperHex(rpc.text(result.get())) != hash) throw Rejected{};
    return true;
}

struct Descriptor {
    int fd;
    explicit Descriptor(int n) : fd(n) {}
    ~Descriptor() { if (fd >= 0) close(fd); }
    Descriptor(const Descriptor&) = delete;
    Descriptor& operator=(const Descriptor&) = delete;
};

struct ImportLock {
    Descriptor file{open((std::string(SOCKET_PATH) + ".import.lock").c_str(),
                         O_WRONLY | O_CLOEXEC | O_NOFOLLOW | O_CREAT, 0600)};
    ImportLock(bool wait = false) {
        struct stat st{};
        if (file.fd < 0 || fstat(file.fd, &st) || !S_ISREG(st.st_mode) ||
            st.st_uid != PEER_UID || (st.st_mode & 077) || flock(file.fd, wait ? LOCK_EX : LOCK_EX | LOCK_NB))
            throw Busy{};
    }
};

struct ImportOptions {
    std::string mode = "new";
    std::string directory;
    std::string previous;
    std::string completion = "inherit";
    std::string confirmation;
    bool verifyOnly = false;
    bool explicitMode = false;
    bool separate = false;

    bool automatic() const { return mode == "auto"; }
    bool updates() const { return mode == "update" || (automatic() && !previous.empty()); }
};

std::string completionPreference(json_t* item) {
    if (!item) return "inherit";
    const auto value = field(item);
    if (value != "inherit" && value != "standard" && value != "full" && value != "incremental")
        throw Invalid{};
    return value;
}

ImportOptions parseOptions(json_t* document, bool magnet = false) {
    ImportOptions value;
    if (!json_is_object(document)) throw Invalid{};
    const char* key;
    json_t* item;
    json_object_foreach(document, key, item) {
        const std::string_view name = key;
        if (magnet && name == "hash") continue;
        if (name != "mode" && name != "directory" && name != "previous" &&
            name != "verify_only" && name != "completion" && name != "separate" && name != "confirmation")
            throw Invalid{};
    }
    value.mode = field(json_object_get(document, "mode"));
    if (auto* dir = json_object_get(document, "directory")) value.directory = field(dir);
    if (auto* prior = json_object_get(document, "previous")) value.previous = upperHex(field(prior));
    if (auto* proof = json_object_get(document, "confirmation")) value.confirmation = upperHex(field(proof));
    auto* separate = json_object_get(document, "separate");
    value.separate = json_is_true(separate);
    value.completion = completionPreference(json_object_get(document, "completion"));
    auto* verifyOnly = json_object_get(document, "verify_only");
    if (!json_is_boolean(verifyOnly) ||
        (value.mode != "new" && value.mode != "reuse" && value.mode != "update" && !value.automatic()) ||
        (value.updates() ? !hashValid(value.previous) : !value.previous.empty()) ||
        (value.mode == "update" && !value.directory.empty()) || (value.updates() && value.separate) ||
        (separate && (!value.automatic() || !json_is_boolean(separate))) ||
        (!value.confirmation.empty() && (!value.automatic() || !hashValid(value.confirmation))))
        throw Invalid{};
    value.verifyOnly = json_is_true(verifyOnly);
    value.explicitMode = true;
    if (value.mode == "update" && value.completion != "incremental") value.completion = "full";
    if (value.automatic()) {
        if (value.completion == "incremental") throw Invalid{};
        if (value.completion == "inherit") value.completion = "standard";
    }
    return value;
}

ImportOptions options(const char* body) {
    if (!body) return {};
    if (strnlen(body, 1025) > 1024) throw Invalid{};
    Json document(json_loads(body, JSON_REJECT_DUPLICATES, nullptr));
    return parseOptions(document.get());
}

struct Session {
    std::string hash, name, directory;
    bool pending = false, metadataOnly = false;
};

std::string normalizeDirectory(std::string path) {
    while (path.size() > 1 && path.back() == '/') path.pop_back();
    return path;
}

bool safeRelativePath(std::string_view path) {
    if (path.empty() || path.size() > 2048 || path.front() == '/' || path.back() == '/')
        return false;
    while (!path.empty()) {
        const auto p = path.find('/');
        const auto field = path.substr(0, p);
        if (field.empty() || field == "." || field == ".." || field.size() > 255 ||
            std::any_of(field.begin(), field.end(), [](unsigned char ch) {
                return ch < ' ' || ch == 127 || ch == '\\';
            })) return false;
        if (p == path.npos) break;
        path.remove_prefix(p + 1);
    }
    return true;
}

bool ownedDownloadPath(const std::string& path) {
    return isDownloadPath(path) &&
           safeRelativePath(std::string_view(path).substr(sizeof(DOWNLOAD_ROOT)));
}

Value target(Rpc& rpc, const std::string& hash = "") {
    auto params = rpc.array();
    rpc.string(params.get(), hash);
    return params;
}

std::string defaultDirectory(Rpc& rpc) {
    auto args = target(rpc);
    const auto directory = normalizeDirectory(rpc.text(rpc.call("directory.default", args.get()).get()));
    if (!ownedDownloadPath(directory)) throw Destination{};
    const auto path = JAIL_ROOT + directory;
    const std::unique_ptr<char, decltype(&std::free)> resolved(realpath(path.c_str(), nullptr), std::free);
    struct stat identity{};
    struct statvfs storage{};
    if (!resolved || path != resolved.get() || stat(path.c_str(), &identity) || !S_ISDIR(identity.st_mode) ||
        access(path.c_str(), W_OK | X_OK) || statvfs(path.c_str(), &storage) || (storage.f_flag & ST_RDONLY))
        throw Destination{};
    return directory;
}

std::vector<Session> sessions(Rpc& rpc) {
    auto args = target(rpc);
    rpc.string(args.get(), "main");
    for (const auto* column : {"d.hash=", "d.name=", "d.directory=", "d.is_meta=", "d.revival_metadata_only="})
        rpc.string(args.get(), column);
    const auto rows = rpc.call("d.multicall2", args.get());
    std::vector<Session> result;
    for (int i = 0, count = rpc.count(rows.get()); i < count; ++i) {
        const auto row = rpc.item(rows.get(), i);
        Session entry{upperHex(rpc.text(rpc.item(row.get(), 0).get())),
                      rpc.text(rpc.item(row.get(), 1).get()),
                      normalizeDirectory(rpc.text(rpc.item(row.get(), 2).get())),
                      rowNumber(rpc, row.get(), 3) != 0, rowNumber(rpc, row.get(), 4) != 0};
        if (!hashValid(entry.hash) || !ownedDownloadPath(entry.directory)) throw Rejected{};
        result.push_back(std::move(entry));
    }
    return result;
}

std::string sessionDirectory(Rpc& rpc) {
    auto args = target(rpc);
    const auto path = normalizeDirectory(rpc.text(rpc.call("session.path", args.get()).get()));
    if (path.empty() || path.front() != '/' || !safeRelativePath(std::string_view(path).substr(1)))
        throw Rejected{};
    return JAIL_ROOT + path;
}

std::string readSessionDescriptor(int fd) {
    struct stat st{};
    if (fd < 0 || fstat(fd, &st) || !S_ISREG(st.st_mode) || st.st_uid != PEER_UID ||
        st.st_size <= 0 || static_cast<uint64_t>(st.st_size) > uploadLimit)
        throw Rejected{};
    std::string bytes(st.st_size, '\0');
    for (size_t readBytes = 0; readBytes < bytes.size();) {
        const auto next = read(fd, bytes.data() + readBytes, bytes.size() - readBytes);
        if (next <= 0) throw Rejected{};
        readBytes += next;
    }
    return bytes;
}

std::string readSessionFile(const std::string& path) {
    Descriptor file{open(path.c_str(), O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK)};
    return readSessionDescriptor(file.fd);
}

struct PathInspection {
    std::set<std::string> folders;
    std::set<std::string> missingFolders;

    // Check existing ancestors once. Never traverse links or use hardlinked
    // destinations, since different declarations could then share an inode.
    bool directoryExists(const std::string& path) {
        if (path == DOWNLOAD_ROOT) return true;
        if (folders.count(path)) return true;
        if (missingFolders.count(path)) return false;
        if (!ownedDownloadPath(path)) throw Destination{};
        const auto parent = path.substr(0, path.rfind('/'));
        if (directoryExists(parent)) {
            struct stat st{};
            if (!lstat((JAIL_ROOT + path).c_str(), &st)) {
                if (!S_ISDIR(st.st_mode)) throw Destination{};
                folders.insert(path);
                return true;
            }
            if (errno != ENOENT) throw Destination{};
        }
        missingFolders.insert(path);
        return false;
    }

    bool fileExists(const std::string& path) {
        if (!ownedDownloadPath(path)) throw Destination{};
        if (!directoryExists(path.substr(0, path.rfind('/')))) return false;
        struct stat st{};
        if (lstat((JAIL_ROOT + path).c_str(), &st)) {
            if (errno == ENOENT) return false;
            throw Destination{};
        }
        if (!S_ISREG(st.st_mode) || st.st_nlink != 1) throw Destination{};
        return true;
    }
};

bool atOrBelow(std::string_view path, std::string_view base) {
    return path == base || (path.size() > base.size() && path[base.size()] == '/' &&
                            path.compare(0, base.size(), base) == 0);
}

bool includesPath(const std::vector<std::string>& sorted, const std::string& path) {
    auto child = std::lower_bound(sorted.begin(), sorted.end(), path + '/');
    if (child != sorted.end() && atOrBelow(*child, path)) return true;
    auto ancestor = std::string_view(path);
    while (!ancestor.empty()) {
        if (std::binary_search(sorted.begin(), sorted.end(), ancestor)) return true;
        const auto slash = ancestor.rfind('/');
        if (slash == ancestor.npos) break;
        ancestor = ancestor.substr(0, slash);
    }
    return false;
}

struct ImportPlan {
    std::string directory;
    std::vector<Session> conflicts;
    Json reply;
};

Json existingImport(const std::string& hash) {
    return Json(json_pack("{s:b,s:b,s:s,s:s}", "accepted", true, "existing", true,
                          "plan", "existing", "hash", hash.c_str()));
}

void setImportConfirmation(ImportPlan& plan, const TorrentMetadata& incoming,
                           const std::string& previous, const std::string& presentFiles) {
    auto ownership = torrent::Object::create_map();
    for (const auto& owner : plan.conflicts) ownership.insert_key(owner.hash, owner.directory);
    auto topology = torrent::Object::create_map();
    topology.insert_key("incoming", incoming.identity.hash);
    topology.insert_key("directory", plan.directory);
    topology.insert_key("previous", previous);
    topology.insert_key("owners", ownership);
    topology.insert_key("present_files", presentFiles);
    const auto confirmation = hexHash(torrent::object_sha1(&topology));
    json_object_set_new(plan.reply.get(), "confirmation", json_string(confirmation.c_str()));
}

void describeAutomaticImport(ImportPlan& plan, const TorrentMetadata& incoming,
                             const ImportOptions& options, size_t existingFiles, const std::string& presentFiles) {
    auto* reply = plan.reply.get();
    json_object_set_new(reply, "hash", json_string(incoming.identity.hash.c_str()));
    if (plan.conflicts.empty()) {
        if (!options.previous.empty()) throw ImportReview{};
        json_object_set_new(reply, "plan", json_string(existingFiles ? "reuse" : "new"));
        if (existingFiles) setImportConfirmation(plan, incoming, "", presentFiles);
        return;
    }

    const bool reserved = std::any_of(plan.conflicts.begin(), plan.conflicts.end(), [](const Session& owner) {
        return owner.pending || owner.metadataOnly;
    });
    json_object_set_new(reply, "can_update", json_boolean(!reserved));
    const auto selected = std::find_if(plan.conflicts.begin(), plan.conflicts.end(), [&](const Session& owner) {
        return owner.hash == options.previous;
    });
    if (!options.previous.empty() && (selected == plan.conflicts.end() || reserved)) throw ImportReview{};
    if (reserved || (selected == plan.conflicts.end() && plan.conflicts.size() > 1)) {
        json_object_set_new(reply, "plan", json_string("ambiguous"));
        return;
    }

    const auto& previous = selected == plan.conflicts.end() ? plan.conflicts.front().hash : selected->hash;
    json_object_set_new(reply, "previous", json_string(previous.c_str()));
    json_object_set_new(reply, "plan", json_string("update"));
    setImportConfirmation(plan, incoming, previous, presentFiles);
}

ImportPlan planImport(Rpc& rpc, const TorrentMetadata& incoming, const ImportOptions& options,
                      const std::string& existingDirectory = {}, bool promoteMetadata = false) {
    const auto current = sessions(rpc);
    ImportPlan plan;
    if (options.automatic()) {
        const auto duplicate = std::find_if(current.begin(), current.end(), [&](const Session& entry) {
            return entry.hash == incoming.identity.hash && !(promoteMetadata && entry.metadataOnly);
        });
        if (duplicate != current.end()) {
            plan.reply = existingImport(incoming.identity.hash);
            return plan;
        }
    }
    const auto base = defaultDirectory(rpc);
    if (!existingDirectory.empty()) {
        plan.directory = existingDirectory;
    } else if (options.mode == "update") {
        const auto old = std::find_if(current.begin(), current.end(), [&](const Session& entry) {
            return entry.hash == options.previous;
        });
        if (old == current.end() || old->pending || old->metadataOnly) throw Invalid{};
        plan.directory = old->directory;
    } else if (!options.directory.empty()) {
        if (!safeRelativePath(options.directory)) throw Destination{};
        plan.directory = base + '/' + options.directory;
    } else if (options.separate) {
        plan.directory = base + "/Torrent-" + incoming.identity.hash + "-separate";
    } else {
        plan.directory = incoming.multi ? base + '/' + incoming.name : base;
    }

    PathInspection inspect;
    if (!ownedDownloadPath(plan.directory)) throw Destination{};
    const bool ready = inspect.directoryExists(plan.directory);
    if (!ready && options.mode == "reuse") throw Destination{};

    std::vector<std::string> planned;
    planned.reserve(incoming.files.size());
    std::string presentFiles;
    if (options.automatic()) presentFiles.resize((incoming.files.size() + 7) / 8);
    size_t existingFiles = 0;
    for (const auto& file : incoming.files) {
        const auto index = planned.size();
        planned.push_back(plan.directory + '/' + file);
        if (inspect.fileExists(planned.back())) {
            ++existingFiles;
            if (!presentFiles.empty()) presentFiles[index / 8] |= static_cast<char>(1u << (index % 8));
        }
    }
    // A torrent cannot declare a file and an intervening directory.
    for (const auto& path : planned) {
        const auto possibleChild = std::lower_bound(planned.begin(), planned.end(), path + '/');
        if (possibleChild != planned.end() && atOrBelow(*possibleChild, path))
            throw Invalid{};
    }

    const auto directory = sessionDirectory(rpc);
    Json found(json_array());
    for (const auto& entry : current) {
        if (entry.hash == incoming.identity.hash) {
            if (!existingDirectory.empty()) continue;
            if (!promoteMetadata || !entry.metadataOnly) throw Duplicate{entry.hash};
        }
        // Check path identity as well as declarations. All managed sessions
        // live under one data bind mount, with symlinks and hardlinks rejected.
        size_t overlap = 0;
        if (entry.pending || entry.metadataOnly) {
            const auto isolated = "/Torrent-" + entry.hash;
            if (entry.directory.size() < isolated.size() ||
                entry.directory.compare(entry.directory.size() - isolated.size(), isolated.size(), isolated))
                throw Collision{entry.hash};
            for (const auto& path : planned)
                if (atOrBelow(path, entry.directory) || atOrBelow(entry.directory, path)) ++overlap;
            if (promoteMetadata && entry.hash == incoming.identity.hash && overlap)
                throw Destination{};
        } else {
            const auto active = validateTorrent(readSessionFile(directory + '/' + entry.hash + ".torrent"), true);
            if (active.identity.hash != entry.hash) throw Rejected{};
            for (const auto& path : active.files) {
                const auto actual = entry.directory + '/' + path;
                inspect.fileExists(actual);
                if (includesPath(planned, actual)) ++overlap;
            }
        }
        if (!overlap) continue;
        if (plan.conflicts.size() >= 16) throw Collision{entry.hash};
        plan.conflicts.push_back(entry);
        json_array_append_new(found.get(), json_pack("{s:s,s:s,s:i}", "hash", entry.hash.c_str(),
            "name", entry.name.c_str(), "shared_files", static_cast<int>(overlap)));
    }

    if (options.separate) {
        if (!plan.conflicts.empty()) throw Collision{plan.conflicts.front().hash};
        if (existingFiles) throw ExistingFiles{};
    }
    plan.reply.reset(json_pack("{s:s,s:I,s:I,s:I,s:i,s:s,s:i,s:o}", "name", incoming.name.c_str(),
        "size_bytes", incoming.bytes, "payload_bytes", incoming.bytes - incoming.padding,
        "padding_bytes", incoming.padding, "file_count", static_cast<int>(incoming.files.size()),
        "directory", plan.directory.c_str(), "existing_files", static_cast<int>(existingFiles),
        "conflicts", found.release()));
    if (options.automatic() && plan.reply)
        describeAutomaticImport(plan, incoming, options, existingFiles, presentFiles);
    if (!plan.reply || json_dumpb(plan.reply.get(), nullptr, 0, JSON_COMPACT) > jsonLimit)
        throw Rejected{};
    return plan;
}

void verifyTrackers(Rpc& rpc, const TorrentIdentity& identity) {
    if (identity.hasTracker) return;
    auto args = target(rpc);
    const auto stats = rpc.call("dht.statistics", args.get());
    const auto dht = rpc.member(stats.get(), "dht");
    if (!dht) throw Rejected{};
    const auto mode = rpc.text(dht.get());
    if (identity.privateTorrent || (mode != "auto" && mode != "on")) throw NoTracker{};
}

void waitLoaded(const std::string& hash) {
    using namespace std::chrono;
    const auto deadline = steady_clock::now() + seconds(4);
    // The daemon may still be parsing a large manifest on the main thread.
    while (!daemonHasTorrent(hash, importReceiveSeconds)) {
        if (steady_clock::now() >= deadline) throw NotLoaded{hash};
        std::this_thread::sleep_for(milliseconds(200));
    }
}

void setString(Rpc& rpc, const char* method, const std::string& hash, std::string_view value) {
    auto args = target(rpc, hash);
    rpc.string(args.get(), value);
    rpc.call(method, args.get());
}

void setCustom(Rpc& rpc, const std::string& hash, const char* key, std::string_view value) {
    auto args = target(rpc, hash);
    rpc.string(args.get(), key);
    rpc.string(args.get(), value);
    rpc.call("d.custom.set", args.get());
}

std::string custom(Rpc& rpc, const std::string& hash, const char* key) {
    auto args = target(rpc, hash);
    rpc.string(args.get(), key);
    return rpc.text(rpc.call("d.custom", args.get()).get());
}

int64_t property(Rpc& rpc, const std::string& hash, const char* key) {
    return rpc.number(rpc.call(key, target(rpc, hash).get()).get());
}

bool reuseCapability(Rpc& rpc) {
    try {
        return property(rpc, "", "revival.reuse.available") == 1;
    } catch (const Rejected&) {
        return false;
    }
}

bool completionCapability(Rpc& rpc) {
    try {
        return property(rpc, "", "revival.completion.available") == 1;
    } catch (const Rejected&) {
        return false;
    }
}

void requireCompletionPolicy(Rpc& rpc, std::string_view policy) {
    if (policy == "inherit") return;
    const auto* command = policy == "incremental" ? "revival.incremental.available" : "revival.completion.available";
    if (property(rpc, "", command) != 1) throw Rejected{};
}

void durableSession(Rpc& rpc, const std::string& hash, std::string_view hold,
                    const ImportOptions* expected = nullptr, std::string_view superseded = {}) {
    if (!property(rpc, hash, "d.save_full_session")) throw Rejected{};
    const auto parent = sessionDirectory(rpc);
    const auto path = parent + '/' + hash + ".torrent";
    Descriptor file{open((path + ".rtorrent").c_str(), O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK)};
    const auto raw = readSessionDescriptor(file.fd);
    torrent::Object data;
    const char* end = raw.data() + raw.size();
    if (torrent::object_read_bencode_c(raw.data(), end, &data) != end ||
        !data.has_key_value("state") || data.get_key_value("state") != 0 ||
        !data.has_key_map("custom") || !data.get_key("custom").has_key_string("revival_hold") ||
        data.get_key("custom").get_key_string("revival_hold") != hold)
        throw Rejected{};
    const auto& dataOptions = data.get_key("custom");
    if (expected && (!dataOptions.has_key_string("revival_completion") ||
                     dataOptions.get_key_string("revival_completion") != expected->completion ||
                     !dataOptions.has_key_string("revival_replaces") ||
                     dataOptions.get_key_string("revival_replaces") != expected->previous))
        throw Rejected{};
    if (!superseded.empty() && (!dataOptions.has_key_string("revival_superseded") ||
        dataOptions.get_key_string("revival_superseded") != superseded)) throw Rejected{};

    // At admission the successor must survive a restart before any other
    // session is persistently blocked on its behalf.
    if (expected && !expected->previous.empty() && (hold == "verify" || hold == "pending")) {
        Descriptor descriptor{open(path.c_str(), O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK)};
        const auto manifest = readSessionDescriptor(descriptor.fd);
        torrent::Object stored;
        const auto* limit = manifest.data() + manifest.size();
        if (torrent::object_read_bencode_c(manifest.data(), limit, &stored) != limit || !stored.has_key_map("info") ||
            hexHash(torrent::object_sha1(&stored.get_key("info"))) != hash || fsync(descriptor.fd)) throw Rejected{};
    }
    Descriptor dir{open(parent.c_str(), O_RDONLY | O_CLOEXEC | O_DIRECTORY | O_NOFOLLOW)};
    if (dir.fd < 0 || fsync(file.fd) || fsync(dir.fd)) throw Rejected{};
}

void releaseSessionHold(Rpc& rpc, const std::string& hash, std::string_view priorHold) {
    try {
        setCustom(rpc, hash, "revival_hold", "");
        durableSession(rpc, hash, "");
    } catch (...) {
        try {
            setCustom(rpc, hash, "revival_hold", priorHold);
            durableSession(rpc, hash, priorHold);
        } catch (...) {}
        throw;
    }
}

struct StagedTorrent {
    std::string path;
    ~StagedTorrent() { if (!path.empty()) unlink(path.c_str()); }
};

void removeProbeFiles(const std::string& folder, const std::string& hash) {
    const auto suffix = "/Torrent-" + hash;
    if (!ownedDownloadPath(folder) || folder.size() < suffix.size() ||
        folder.compare(folder.size() - suffix.size(), suffix.size(), suffix)) return;
    constexpr int openDirectory = O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC;
    Descriptor parent{open(JAIL_ROOT DOWNLOAD_ROOT, openDirectory)};
    auto relative = std::string_view(folder).substr(sizeof(DOWNLOAD_ROOT));
    if (parent.fd < 0) return;
    // Keep the cleanup anchored to the managed download mount even when a
    // writer outside rTorrent changes a staging directory's ancestors.
    for (auto slash = relative.find('/'); slash != relative.npos; slash = relative.find('/')) {
        const auto component = std::string(relative.substr(0, slash));
        Descriptor next{openat(parent.fd, component.c_str(), openDirectory)};
        if (next.fd < 0) return;
        std::swap(parent.fd, next.fd);
        relative.remove_prefix(slash + 1);
    }
    const auto leaf = std::string(relative);
    Descriptor directory{openat(parent.fd, leaf.c_str(), openDirectory)};
    struct stat identity{};
    if (directory.fd < 0 || fstat(directory.fd, &identity) || identity.st_uid != PEER_UID ||
        (identity.st_mode & (S_IWGRP | S_IWOTH))) return;
    std::string lowercase = hash;
    for (char& byte : lowercase)
        if (byte >= 'A' && byte <= 'F') byte += 'a' - 'A';
    unlinkat(directory.fd, (lowercase + ".meta").c_str(), 0);
    if (lowercase != hash) unlinkat(directory.fd, (hash + ".meta").c_str(), 0);
    struct stat current{};
    if (!fstatat(parent.fd, leaf.c_str(), &current, AT_SYMLINK_NOFOLLOW) &&
        identity.st_dev == current.st_dev && identity.st_ino == current.st_ino)
        unlinkat(parent.fd, leaf.c_str(), AT_REMOVEDIR);
}

// rTorrent creates the final root, but expects its parents to exist.
// Only create explicitly requested components after the collision checks.
void ensureMagnetParents(const std::string& base, std::string_view relative) {
    constexpr int flags = O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC | O_RDONLY;
    Descriptor parent{open((JAIL_ROOT + base).c_str(), flags)};
    if (parent.fd < 0 || !safeRelativePath(relative)) throw Destination{};
    for (auto end = relative.find('/'); end != relative.npos; end = relative.find('/')) {
        const auto part = std::string(relative.substr(0, end));
        const auto mask = umask(0077);
        const int result = mkdirat(parent.fd, part.c_str(), 0700);
        const int error = errno;
        umask(mask);
        if (result && error != EEXIST) throw Destination{};
        Descriptor next{openat(parent.fd, part.c_str(), flags)};
        if (next.fd < 0) throw Destination{};
        std::swap(parent.fd, next.fd);
        relative.remove_prefix(end + 1);
    }
}

// The session directory is private. A missing, old or partial receipt never
// grants permission to delete a file. No receipt is needed for queue removal.
struct CleanupUnavailable {};
struct CleanupChanged {};
struct CleanupPartial {};

std::string beginReceipt(Rpc& rpc, const std::string& hash, const std::string& directory, std::string& id) {
    const auto path = revival_files::receipt(sessionDirectory(rpc), hash);
    Descriptor fd{open(path.c_str(), O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW, 0600)};
    if (fd.fd < 0) return {};
    torrent::Object generation(hash + directory + std::to_string(
        std::chrono::steady_clock::now().time_since_epoch().count()));
    id = hexHash(torrent::object_sha1(&generation));
    if (write(fd.fd, id.data(), id.size()) == static_cast<ssize_t>(id.size())) return path;
    unlink(path.c_str());
    return {};
}

Json admitTorrent(Rpc& rpc, const TorrentMetadata& metadata, std::string input,
                  const ImportOptions& options, bool inspect, const std::string& probeFolder = {}) {
    if (options.explicitMode && !reuseCapability(rpc)) throw Rejected{};
    requireCompletionPolicy(rpc, options.completion);
    const auto plan = planImport(rpc, metadata, options, {}, !probeFolder.empty());
    if (json_is_true(json_object_get(plan.reply.get(), "existing")))
        return Json(json_incref(plan.reply.get()));
    verifyTrackers(rpc, metadata.identity);
    if (inspect) return Json(json_incref(plan.reply.get()));
    const auto& hash = metadata.identity.hash;

    if (options.automatic()) {
        const auto* confirmation = json_string_value(json_object_get(plan.reply.get(), "confirmation"));
        const bool overlapping = !plan.conflicts.empty();
        const bool reuse = json_integer_value(json_object_get(plan.reply.get(), "existing_files")) != 0;
        if (options.confirmation.empty() && options.previous.empty() &&
            (overlapping || (reuse && !options.verifyOnly))) {
            json_object_set_new(plan.reply.get(), "review", json_true());
            json_object_set_new(plan.reply.get(), "accepted", json_false());
            return Json(json_incref(plan.reply.get()));
        }
        if ((overlapping && !options.updates()) || (options.updates() && options.confirmation.empty()) ||
            (!options.confirmation.empty() && (!confirmation || options.confirmation != confirmation)))
            throw ImportReview{};
    } else if (options.mode == "update") {
        if (plan.conflicts.empty() || plan.conflicts.front().hash != options.previous)
            throw Invalid{};
        if (plan.conflicts.size() != 1) throw Collision{plan.conflicts[1].hash};
    } else if (!plan.conflicts.empty()) {
        throw Collision{plan.conflicts.front().hash};
    }
    if (options.explicitMode && options.mode == "new" &&
        json_integer_value(json_object_get(plan.reply.get(), "existing_files")) != 0)
        throw ExistingFiles{};
    for (const auto& owner : plan.conflicts) {
        if (!custom(rpc, owner.hash, "revival_hold").empty()) throw Protected{owner.hash};
    }

    // Use the existing socket directory, visible at the same path in the
    // daemon's jail, to avoid large XML-RPC base64 and parsing buffers.
    StagedTorrent stage;
    std::string pattern = std::string(SOCKET_PATH).substr(0, std::string(SOCKET_PATH).rfind('/')) +
                          "/revival-import.XXXXXX";
    Descriptor fd{mkostemp(pattern.data(), O_CLOEXEC)};
    if (fd.fd < 0) throw Offline{};
    stage.path = std::move(pattern);
    for (size_t done = 0; done < input.size();) {
        const auto size = write(fd.fd, input.data() + done, input.size() - done);
        if (size <= 0) throw Offline{};
        done += size;
    }
    std::string().swap(input);
    auto args = target(rpc);
    rpc.string(args.get(), stage.path);
    rpc.string(args.get(), "d.custom.set=revival_hold,pending");
    if (!probeFolder.empty()) {
        if (!property(rpc, hash, "d.revival_metadata_only") || property(rpc, hash, "d.is_meta"))
            throw Rejected{};
        if (!revival_revalidate(&acquisition)) throw StorageChanged{};
        if (options.automatic() && !options.separate && !options.directory.empty() && !options.verifyOnly)
            ensureMagnetParents(defaultDirectory(rpc), options.directory);
        rpc.call("d.erase", target(rpc, hash).get());
        removeProbeFiles(probeFolder, hash);
    } else if (daemonHasTorrent(hash)) {
        throw Duplicate{hash};
    }
    rpc.call("load.verbose", args.get());
    waitLoaded(hash);
    std::vector<std::string> held;
    held.reserve(plan.conflicts.size());
    std::string createdPath;
    const auto cancelUnstarted = [&]() {
        rpc.call("d.erase", target(rpc, hash).get());
        if (!createdPath.empty()) unlink(createdPath.c_str());
        // The payload could only have been opened for reading. A failed
        // release leaves its predecessor blocked until reviewed again.
        for (const auto& predecessor : held) {
            try { releaseSessionHold(rpc, predecessor, hash); } catch (...) {}
        }
    };
    try {
        setString(rpc, "d.tied_to_file.set", hash, "");
        setString(rpc, "d.directory_base.set", hash, plan.directory);
        if (options.explicitMode && plan.conflicts.empty() && !options.verifyOnly) {
            std::string generation;
            createdPath = beginReceipt(rpc, hash, plan.directory, generation);
            if (!createdPath.empty()) setCustom(rpc, hash, "revival_created", generation);
        }
        setCustom(rpc, hash, "revival_replaces", options.previous);
        setCustom(rpc, hash, "revival_completion", options.completion);
        setCustom(rpc, hash, "revival_hold", options.verifyOnly ? "verify" : "pending");
        durableSession(rpc, hash, options.verifyOnly ? "verify" : "pending", &options);

        for (const auto& owner : plan.conflicts) {
            const auto& predecessor = owner.hash;
            rpc.call("d.stop", target(rpc, predecessor).get());
            rpc.call("d.close", target(rpc, predecessor).get());
            if (property(rpc, predecessor, "d.is_open") || property(rpc, predecessor, "d.is_active") ||
                property(rpc, predecessor, "d.state")) throw Rejected{};
            held.push_back(predecessor);
            setCustom(rpc, predecessor, "revival_hold", hash);
            durableSession(rpc, predecessor, hash);
        }
        if (!revival_revalidate(&acquisition)) throw StorageChanged{};
        if (options.verifyOnly) {
            rpc.call("d.check_hash", target(rpc, hash).get());
        } else {
            setCustom(rpc, hash, "revival_hold", "");
            durableSession(rpc, hash, "", &options);
        }
    } catch (...) {
        cancelUnstarted();
        throw;
    }
    if (options.explicitMode && !options.verifyOnly) {
        try {
            rpc.call("d.start", target(rpc, hash).get());
        } catch (const StorageChanged&) {
            // Definitely rejected before dispatch. A lost response after
            // sending the command cannot safely trigger this rollback.
            cancelUnstarted();
            throw;
        }
    }
    return options.explicitMode ?
        Json(json_pack("{s:b,s:s,s:s}", "accepted", true, "hash", hash.c_str(),
                       "directory", plan.directory.c_str())) :
        Json(json_pack("{s:b,s:s}", "accepted", true, "hash", hash.c_str()));
}

Json importFile(std::string input, const ImportOptions& options, bool inspect) {
    ImportLock lock;
    Rpc rpc(importReceiveSeconds);
    auto metadata = validateTorrent(input);
    return admitTorrent(rpc, metadata, std::move(input), options, inspect);
}

std::string quoteCommand(const std::string& value) {
    std::string quoted = "\"";
    for (const char ch : value) {
        if (ch == '"' || ch == '\\') quoted += '\\';
        quoted += ch;
    }
    return quoted + '"';
}

// admin-broker uses 0117 for its socket. Inheriting that file mask for
// mkdir(0755) left the daemon unable to look up even its own .meta file.
bool createMagnetDirectory(const std::string& path) {
    // One single-threaded helper per request. Keep the mask local to mkdir.
    const auto mask = umask(0077);
    const int result = mkdir(path.c_str(), 0700);
    const int error = errno;
    umask(mask);
    if (!result) return true;
    if (error != EEXIST) throw Destination{};
    return false;
}

void checkEmptyMagnetDirectory(const std::string& path, bool legacy) {
    Descriptor fd{open(path.c_str(), O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC)};
    struct stat identity{};
    if (fd.fd < 0 || fstat(fd.fd, &identity) || identity.st_uid != PEER_UID ||
        (identity.st_mode & (S_IWGRP | S_IWOTH))) throw Destination{};
    const auto mode = identity.st_mode & 07777;
    const bool repair = legacy && mode == 0640;
    if (!repair && (mode & 0700) != 0700) throw Destination{};
    auto closeEntries = [](DIR* directory) { closedir(directory); };
    std::unique_ptr<DIR, decltype(closeEntries)> entries(fdopendir(fd.fd), closeEntries);
    if (!entries) throw Destination{};
    fd.fd = -1;
    errno = 0;
    while (const auto* entry = readdir(entries.get())) {
        const std::string_view name = entry->d_name;
        if (name != "." && name != "..") throw Destination{};
    }
    if (errno) throw Destination{};
    // Only the open inode of an empty, failed, metadata-only session.
    if (repair && fchmod(dirfd(entries.get()), mode | S_IXUSR)) throw Destination{};
}

void checkMagnetDirectory(Rpc& rpc, const std::string& folder) {
    const auto directory = sessionDirectory(rpc);
    PathInspection inspect;
    for (const auto& entry : sessions(rpc)) {
        if (!atOrBelow(folder, entry.directory) && !atOrBelow(entry.directory, folder)) continue;
        if (entry.pending) throw Collision{entry.hash};
        const auto metadata = validateTorrent(readSessionFile(directory + '/' + entry.hash + ".torrent"), true);
        if (metadata.identity.hash != entry.hash) throw Rejected{};
        for (const auto& file : metadata.files) {
            const auto path = entry.directory + '/' + file;
            inspect.fileExists(path);
            if (atOrBelow(folder, path) || atOrBelow(path, folder)) throw Collision{entry.hash};
        }
    }
}

Json magnetStatus(Rpc& rpc, const std::string& hash) {
    return Json(json_pack("{s:b,s:s,s:b}", "accepted", true, "hash", hash.c_str(),
                          "metadata_pending", property(rpc, hash, "d.is_meta") != 0));
}

// A closed metadata session may still be in the started view. Repeating
// d.start alone then leaves it closed. Only retry on explicit user action.
void retryMetadata(Rpc& rpc, const std::string& hash) {
    if (!property(rpc, hash, "d.revival_metadata_only") || !property(rpc, hash, "d.is_meta") ||
        !custom(rpc, hash, "revival_hold").empty() ||
        property(rpc, hash, "d.is_hash_checking") || property(rpc, hash, "d.is_active") ||
        property(rpc, hash, "d.is_open")) throw VerificationPending{};
    if (property(rpc, hash, "d.hashing")) {
        // A failed initial open leaves d.hashing set even though no check
        // is running. Never interrupt a queued or running verification.
        if (!property(rpc, hash, "d.hashing_failed")) throw VerificationPending{};
        const auto folder = normalizeDirectory(rpc.text(rpc.call("d.directory", target(rpc, hash).get()).get()));
        if (folder != defaultDirectory(rpc) + "/Torrent-" + hash) throw Destination{};
        checkEmptyMagnetDirectory(JAIL_ROOT + folder, true);
    }
    if (property(rpc, hash, "d.state"))
        rpc.call("d.stop", target(rpc, hash).get());
    // Recheck before dispatch. The daemon also locks the resolved payload.
    if (!property(rpc, hash, "d.is_meta") || !property(rpc, hash, "d.revival_metadata_only"))
        throw VerificationPending{};
    rpc.call("d.start", target(rpc, hash).get());
}

Json importMagnet(std::string magnet, std::string_view completion, bool probe, bool automatic, const std::string& start = {}) {
    ImportLock lock;
    const auto identity = normalizeMagnet(magnet);
    Rpc rpc;
    if (probe && !completionCapability(rpc)) throw Rejected{};
    requireCompletionPolicy(rpc, completion);
    if (daemonHasTorrent(identity.hash)) {
        if (!probe || !property(rpc, identity.hash, "d.revival_metadata_only")) {
            if (automatic) return existingImport(identity.hash);
            throw Duplicate{identity.hash};
        }
        if (property(rpc, identity.hash, "d.is_meta") && !property(rpc, identity.hash, "d.is_open") &&
            (!property(rpc, identity.hash, "d.hashing") || property(rpc, identity.hash, "d.hashing_failed")))
            retryMetadata(rpc, identity.hash);
        return magnetStatus(rpc, identity.hash);
    }
    const auto base = defaultDirectory(rpc);
    verifyTrackers(rpc, identity);
    const auto folder = base + "/Torrent-" + identity.hash;
    const auto hostPath = JAIL_ROOT + folder;
    // Reserve the entire root while the payload manifest is unknown. A failed
    // native load can leave an empty root behind, so verify it before retry.
    checkMagnetDirectory(rpc, folder);
    const bool created = createMagnetDirectory(hostPath);
    if (!created) checkEmptyMagnetDirectory(hostPath, false);
    auto args = target(rpc);
    rpc.string(args.get(), magnet);
    rpc.string(args.get(), "d.directory_base.set=" + quoteCommand(folder));
    if (probe) rpc.string(args.get(), "d.custom.set=revival_metadata_only,1");
    else if (completion != "inherit")
        rpc.string(args.get(), "d.custom.set=revival_completion," + std::string(completion));
    // The native magnet factory preserves these commands across the metadata
    // transition. Only an explicit Add request can opt into automatic admission.
    if (!start.empty()) rpc.string(args.get(), "d.custom.set=revival_auto," + start);
    try {
        rpc.call("load.start_verbose", args.get());
        waitLoaded(identity.hash);
    } catch (const NotLoaded&) {
        // The asynchronous native load may still complete. Do not remove its directory.
        throw;
    } catch (...) {
        if (created) rmdir(hostPath.c_str());
        throw;
    }
    if (probe) {
        if (!property(rpc, identity.hash, "d.revival_metadata_only")) throw Rejected{};
        return magnetStatus(rpc, identity.hash);
    }
    return reuseCapability(rpc) ?
        Json(json_pack("{s:b,s:s,s:s}", "accepted", true, "hash", identity.hash.c_str(),
                       "directory", folder.c_str())) :
        Json(json_pack("{s:b,s:s}", "accepted", true, "hash", identity.hash.c_str()));
}

torrent::Object probeMetainfo(Rpc& rpc, const std::string& hash) {
    const auto raw = readSessionFile(sessionDirectory(rpc) + '/' + hash + ".torrent");
    torrent::Object data;
    const auto* end = raw.data() + raw.size();
    if (torrent::object_read_bencode_c(raw.data(), end, &data) != end || !data.has_key_map("info"))
        throw Rejected{};
    auto manifest = torrent::Object::create_map();
    for (const auto* key : {"info", "announce", "announce-list"})
        if (data.has_key(key)) manifest.insert_key(key, torrent::Object()).swap(data.get_key(key));
    return manifest;
}

Json magnetAdmission(const std::string& hash, ImportOptions options, bool inspect, bool onArrival = false, bool useSaved = false) {
    ImportLock lock(onArrival);
    Rpc rpc(importReceiveSeconds);
    if (!completionCapability(rpc)) throw Rejected{};
    if (!onArrival) waitLoaded(hash);
    if (onArrival || useSaved) {
        if (onArrival && (!property(rpc, hash, "d.revival_metadata_only") || property(rpc, hash, "d.is_meta")))
            return {};
        auto intent = custom(rpc, hash, "revival_auto");
        if (onArrival && intent.empty()) return {};
        if (!custom(rpc, hash, "revival_hold").empty()) throw VerificationPending{};
        if (intent.empty()) intent = custom(rpc, hash, "revival_requested");
        // Legacy metadata sessions had no saved options.
        if (intent.empty()) intent = "S";
        if (intent[0] != 'S' && intent[0] != 'F') throw Invalid{};
        options.mode = "auto";
        options.explicitMode = true;
        options.completion = intent[0] == 'F' ? "full" : "standard";
        options.directory = percentDecode(std::string_view(intent).substr(1));
        if (!options.directory.empty() && !safeRelativePath(options.directory)) throw Destination{};
        if (onArrival) setCustom(rpc, hash, "revival_requested", intent);
    }
    if (!property(rpc, hash, "d.revival_metadata_only")) {
        if (options.automatic()) return existingImport(hash);
        throw Duplicate{hash};
    }
    if (property(rpc, hash, "d.is_meta")) {
        if (!inspect) throw VerificationPending{};
        return magnetStatus(rpc, hash);
    }
    const auto folder = normalizeDirectory(rpc.text(rpc.call("d.directory", target(rpc, hash).get()).get()));
    const auto suffix = "/Torrent-" + hash;
    if (!ownedDownloadPath(folder) || folder.size() < suffix.size() ||
        folder.compare(folder.size() - suffix.size(), suffix.size(), suffix) ||
        property(rpc, hash, "d.state") || property(rpc, hash, "d.is_active") || property(rpc, hash, "d.is_open"))
        throw Rejected{};
    if (onArrival) {
        if (folder != defaultDirectory(rpc) + suffix) throw Destination{};
        setCustom(rpc, hash, "revival_auto", "");
    }
    TorrentMetadata metadata;
    std::string input;
    {
        auto manifest = probeMetainfo(rpc, hash);
        const bool normalizeInfo = manifest.get_key("info").flags() & torrent::Object::flag_unordered;
        if (!inspect || normalizeInfo) {
            std::ostringstream stream;
            torrent::object_write_bencode(&stream, &manifest);
            input = std::move(stream).str();
            if (input.size() > uploadLimit) throw Rejected{};
        }
        metadata = normalizeInfo ? validateTorrent(input) : validateTorrent(manifest);
        if (metadata.identity.hash != hash) throw Rejected{};
    }
    auto result = admitTorrent(rpc, metadata, std::move(input), options, inspect, folder);
    if (useSaved && json_is_true(json_object_get(result.get(), "review"))) {
        json_object_set_new(result.get(), "requested_directory", json_string(options.directory.c_str()));
        json_object_set_new(result.get(), "completion", json_string(options.completion.c_str()));
    }
    if (inspect) json_object_set_new(result.get(), "metadata_pending", json_false());
    return result;
}

// The daemon atomically publishes HASH.torrent when metadata resolves.
// Resume saves only replace the sidecars. No timer or directory walk.
int watchMagnets(const char* session) {
    Descriptor events{inotify_init1(IN_CLOEXEC)};
    if (events.fd < 0 || inotify_add_watch(events.fd, session, IN_MOVED_TO | IN_ONLYDIR | IN_DONT_FOLLOW) < 0)
        return 3;
    alignas(inotify_event) char buffer[4096];
    for (;;) {
        const auto size = read(events.fd, buffer, sizeof(buffer));
        if (size < 0 && errno == EINTR) continue;
        if (size <= 0) return 3;
        for (auto pos = buffer; pos < buffer + size;) {
            const auto* event = reinterpret_cast<const inotify_event*>(pos);
            pos += sizeof(*event) + event->len;
            if (event->mask & IN_IGNORED) return 3;
            if (!(event->mask & IN_MOVED_TO) || !event->len) continue;
            const std::string_view name(event->name);
            if (name.size() != 48 || name.substr(40) != ".torrent" || !hashValid(name.substr(0, 40))) continue;
            try {
                if (revival_permit(&acquisition))
                    magnetAdmission(upperHex(name.substr(0, 40)), {}, false, true);
            } catch (...) {
                // Leave unresolved admissions to the normal manual action.
                fputs("rTorrent: automatic admission unavailable. Check the queue.\n", stderr);
            }
        }
    }
}

void resumeImport(Rpc& rpc, const std::string& hash, bool confirmDownload) {
    if (property(rpc, hash, "d.revival_metadata_only")) throw VerificationPending{};
    const auto hold = custom(rpc, hash, "revival_hold");
    const bool verification = hold == "verify";
    if (!hold.empty() && !verification) throw Protected{hold};
    if (verification != confirmDownload)
        throw VerificationPending{};
    if (verification && (property(rpc, hash, "d.hashing") || property(rpc, hash, "d.is_hash_checking") ||
                         !property(rpc, hash, "d.is_hash_checked") ||
                         property(rpc, hash, "d.hashing_failed")))
        throw VerificationPending{};

    const auto location = normalizeDirectory(rpc.text(rpc.call("d.directory", target(rpc, hash).get()).get()));
    if (property(rpc, hash, "d.is_meta")) {
        if (!atOrBelow(location, defaultDirectory(rpc) + "/Torrent-" + hash))
            throw Collision{hash};
    } else {
        const auto metadata = validateTorrent(readSessionFile(sessionDirectory(rpc) + '/' + hash + ".torrent"), true);
        if (metadata.identity.hash != hash) throw Rejected{};
        const auto plan = planImport(rpc, metadata, {}, location);
        const auto previous = custom(rpc, hash, "revival_replaces");
        for (const auto& conflict : plan.conflicts) {
            if (previous.empty() || custom(rpc, conflict.hash, "revival_hold") != hash ||
                property(rpc, conflict.hash, "d.is_active") || property(rpc, conflict.hash, "d.state"))
                throw Collision{conflict.hash};
        }
    }

    if (verification) {
        if (!revival_revalidate(&acquisition)) throw StorageChanged{};
        releaseSessionHold(rpc, hash, "verify");
    }
    try {
        rpc.call("d.start", target(rpc, hash).get());
    } catch (const StorageChanged&) {
        // This veto precedes the first byte of d.start. Never infer that
        // a transport failure means the daemon has not started the item.
        if (verification) {
            setCustom(rpc, hash, "revival_hold", "verify");
            durableSession(rpc, hash, "verify");
        }
        throw;
    }
}

std::vector<std::string> heldPredecessors(Rpc& rpc, const std::string& successor) {
    auto params = target(rpc);
    rpc.string(params.get(), "main");
    rpc.string(params.get(), "d.hash=");
    rpc.string(params.get(), "d.custom=revival_hold");
    const auto rows = rpc.call("d.multicall2", params.get());
    std::vector<std::string> result;
    for (int i = 0, count = rpc.count(rows.get()); i < count; ++i) {
        const auto row = rpc.item(rows.get(), i);
        if (rpc.text(rpc.item(row.get(), 1).get()) != successor) continue;
        auto predecessor = upperHex(rpc.text(rpc.item(row.get(), 0).get()));
        if (!hashValid(predecessor) || predecessor == successor) throw Rejected{};
        result.push_back(std::move(predecessor));
    }
    return result;
}

void removeImport(Rpc& rpc, const std::string& hash) {
    if (property(rpc, hash, "d.revival_metadata_only")) {
        const auto location = normalizeDirectory(rpc.text(rpc.call("d.directory", target(rpc, hash).get()).get()));
        rpc.call("d.erase", target(rpc, hash).get());
        removeProbeFiles(location, hash);
        return;
    }
    const auto previous = custom(rpc, hash, "revival_replaces");
    const auto hold = custom(rpc, hash, "revival_hold");
    const bool waiting = hold == "verify" || hold == "pending";
    const auto complete = !waiting && property(rpc, hash, "d.complete") != 0;
    const auto predecessors = hashValid(previous) ? heldPredecessors(rpc, hash) : std::vector<std::string>{};
    // Keep a predecessor stopped if an update may already have written data.
    // The superseded label then survives removal of the completed successor.
    if (complete) {
        for (const auto& predecessor : predecessors) {
            setCustom(rpc, predecessor, "revival_superseded", hash);
            durableSession(rpc, predecessor, hash, nullptr, hash);
        }
    }
    if (waiting && !predecessors.empty()) {
        // Keep the blocked successor available to retry the release if it
        // fails halfway. Its pending or verify hold still prevents writes.
        rpc.call("d.stop", target(rpc, hash).get());
        rpc.call("d.close", target(rpc, hash).get());
        durableSession(rpc, hash, hold);
        for (const auto& predecessor : predecessors) releaseSessionHold(rpc, predecessor, hash);
    }
    const auto receipt = revival_files::receipt(sessionDirectory(rpc), hash);
    rpc.call("d.erase", target(rpc, hash).get());
    unlink(receipt.c_str());
}

// Resolve every component below the managed root using directory descriptors.
// The request contains only the info hash and confirmation, never a path.
struct LocalEntry {
    Descriptor parent{open(JAIL_ROOT DOWNLOAD_ROOT, O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC | O_RDONLY)};
    std::string name;
    LocalEntry(const std::string& path) {
        if (parent.fd < 0 || !ownedDownloadPath(path)) throw Destination{};
        size_t start = sizeof(DOWNLOAD_ROOT);
        for (;;) {
            auto end = path.find('/', start);
            if (end == path.npos) break;
            Descriptor next{openat(parent.fd, path.substr(start, end - start).c_str(),
                                   O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC | O_RDONLY)};
            if (next.fd < 0) throw Destination{};
            std::swap(next.fd, parent.fd);
            start = end + 1;
        }
        name = path.substr(start);
    }
    std::string id(const std::string& path, bool directory) const {
        Descriptor fd{openat(parent.fd, name.c_str(), O_PATH | O_NOFOLLOW | O_CLOEXEC)};
        return revival_files::identity(fd.fd, path, directory);
    }
};

struct CleanupPlan {
    std::string directory;
    std::vector<std::pair<std::string,std::string>> files;
    std::map<std::string,std::string> folders;
    std::string confirmation;
    int kept = 0;
};

CleanupPlan cleanupPlan(Rpc& rpc, const std::string& hash) {
    if (property(rpc, hash, "d.revival_metadata_only") || property(rpc, hash, "d.is_meta") ||
        property(rpc, hash, "d.complete") || !custom(rpc, hash, "revival_hold").empty() ||
        !custom(rpc, hash, "revival_replaces").empty() || !custom(rpc, hash, "revival_superseded").empty())
        throw CleanupUnavailable{};
    const auto generation = custom(rpc, hash, "revival_created");
    if (!hashValid(generation)) throw CleanupUnavailable{};
    const auto session = sessionDirectory(rpc);
    const auto ledger = readSessionFile(revival_files::receipt(session, hash));
    if (ledger.size() % 20 || ledger.compare(0, 40, generation)) throw CleanupUnavailable{};
    std::set<std::string> created;
    for (size_t i = 40; i < ledger.size(); i += 20) created.insert(ledger.substr(i, 20));
    const auto metadata = validateTorrent(readSessionFile(session + '/' + hash + ".torrent"), true);
    if (metadata.identity.hash != hash) throw Rejected{};
    const auto dir = normalizeDirectory(rpc.text(rpc.call("d.directory", target(rpc, hash).get()).get()));
    if (dir.empty()) throw Destination{};
    const auto plan = planImport(rpc, metadata, {}, dir);
    if (!plan.conflicts.empty()) throw Collision{plan.conflicts.front().hash};

    CleanupPlan result;
    result.directory = dir;
    std::string snapshot = generation;
    std::set<std::string> folders;
    PathInspection inspect;
    for (const auto& file : metadata.files) {
        const auto path = dir + '/' + file;
        if (!inspect.fileExists(path)) continue;
        auto id = LocalEntry(path).id(path, false);
        if (!created.count(id)) {
            ++result.kept;
            continue;
        }
        snapshot += id;
        result.files.emplace_back(path, id);
        auto parent = path.substr(0, path.rfind('/'));
        while (parent.size() >= dir.size() && folders.insert(parent).second) {
            if (parent == dir) break;
            parent.resize(parent.rfind('/'));
        }
    }
    if (result.files.empty()) throw CleanupUnavailable{};
    const auto base = defaultDirectory(rpc);
    for (const auto& path : folders) {
        if (atOrBelow(base, path)) continue;
        const auto id = LocalEntry(path).id(path, true);
        if (created.count(id)) result.folders.emplace(path, id);
    }
    torrent::Object token(snapshot + ':' + std::to_string(result.kept));
    result.confirmation = hexHash(torrent::object_sha1(&token));
    return result;
}

// Move one entry at a time into a private directory on the same filesystem.
// Recheck the moved inode before unlinking it. Never overwrite a replacement
// when putting back a file that raced the original check.
void deleteCreatedFiles(const CleanupPlan& plan) {
    LocalEntry staging(plan.directory + "/.revival-cancel-" + plan.confirmation);
    const int root = staging.parent.fd;
    if (!revival_revalidate(&acquisition)) throw StorageChanged{};
    // The broker inherits the SCGI socket umask (0117) which strips directory traversal.
    const mode_t prior = umask(0077);
    const int made = mkdirat(root, staging.name.c_str(), 0700);
    umask(prior);
    if (made) throw CleanupChanged{};
    Descriptor scratch{openat(root, staging.name.c_str(), O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC)};
    struct stat st{};
    if (scratch.fd < 0 || fstat(scratch.fd, &st) || st.st_uid != PEER_UID || (st.st_mode & 077))
        throw CleanupChanged{};
    try {
        size_t count = 0;
        for (const auto& [path, id] : plan.files) {
            if (count++ % 32 == 0 && !revival_revalidate(&acquisition)) throw StorageChanged{};
            LocalEntry file(path);
            if (file.id(path, false) != id) throw CleanupChanged{};
            const auto leaf = file.name.c_str();
            if (renameat2(file.parent.fd, leaf, scratch.fd, leaf, RENAME_NOREPLACE)) throw CleanupPartial{};
            Descriptor moved{openat(scratch.fd, leaf, O_PATH | O_NOFOLLOW | O_CLOEXEC)};
            if (revival_files::identity(moved.fd, path, false) != id || unlinkat(scratch.fd, leaf, 0)) {
                if (renameat2(scratch.fd, leaf, file.parent.fd, leaf, RENAME_NOREPLACE)) throw CleanupPartial{};
                throw CleanupChanged{};
            }
        }
    } catch (...) {
        unlinkat(root, staging.name.c_str(), AT_REMOVEDIR);
        throw;
    }
    if (unlinkat(root, staging.name.c_str(), AT_REMOVEDIR)) throw CleanupPartial{};
    size_t count = 0;
    for (auto it = plan.folders.rbegin(); it != plan.folders.rend(); ++it) {
        if (count++ % 32 == 0 && !revival_revalidate(&acquisition)) throw StorageChanged{};
        LocalEntry folder(it->first);
        if (folder.id(it->first, true) != it->second) throw CleanupChanged{};
        if (unlinkat(folder.parent.fd, folder.name.c_str(), AT_REMOVEDIR) && errno != ENOTEMPTY)
            throw CleanupPartial{};
    }
}

Json cancelDownload(Rpc& rpc, const std::string& hash, const std::string& confirmation) {
    if (!revival_permit(&acquisition)) throw StorageChanged{};
    ImportLock lock;
    auto plan = cleanupPlan(rpc, hash);
    if (confirmation.empty())
        return Json(json_pack("{s:s,s:s,s:i,s:i}", "hash", hash.c_str(), "confirmation", plan.confirmation.c_str(),
                              "files", static_cast<int>(plan.files.size()), "kept", plan.kept));
    if (confirmation != plan.confirmation) throw CleanupChanged{};
    if (!revival_revalidate(&acquisition)) throw StorageChanged{};
    rpc.call("d.stop", target(rpc, hash).get());
    rpc.call("d.close", target(rpc, hash).get());
    if (property(rpc, hash, "d.is_open") || property(rpc, hash, "d.is_active") ||
        property(rpc, hash, "d.state") || property(rpc, hash, "d.hashing")) throw CleanupChanged{};
    durableSession(rpc, hash, "");
    plan = cleanupPlan(rpc, hash);
    if (confirmation != plan.confirmation) throw CleanupChanged{};
    try {
        deleteCreatedFiles(plan);
        if (!revival_revalidate(&acquisition)) throw StorageChanged{};
        removeImport(rpc, hash);
    } catch (...) {
        // No automatic repeat after a potentially partial destructive action.
        throw CleanupPartial{};
    }
    return Json(json_pack("{s:b,s:i,s:i}", "accepted", true, "removed", static_cast<int>(plan.files.size()),
                          "kept", plan.kept));
}

Json pieceMap(Rpc& rpc, xmlrpc_value* args, const std::string& hash) {
    const auto total = rpc.number(rpc.call("d.size_chunks", args).get());
    const auto done = rpc.number(rpc.call("d.completed_chunks", args).get());
    const auto bits = rpc.text(rpc.call("d.bitfield", args).get());
    if (total < 0 || total > std::numeric_limits<uint32_t>::max() || done < 0 || done > total ||
        (!bits.empty() && bits.size() != static_cast<size_t>(((total + 7) / 8) * 2))) throw Rejected{};
    Json groups(json_array());
    if (!bits.empty() && total > 0) {
        constexpr int64_t maxGroups = 128;
        const auto groupSize = (total + maxGroups - 1) / maxGroups;
        for (int64_t first = 0; first < total; first += groupSize) {
            const auto count = std::min(groupSize, total - first);
            int64_t complete = 0;
            for (auto index = first; index < first + count; ++index) {
                const char* digit = bits.data() + index / 4;
                unsigned unpacked = 0;
                if (std::from_chars(digit, digit + 1, unpacked, 16).ec != std::errc{}) throw Rejected{};
                complete += (unpacked >> (3 - index % 4)) & 1;
            }
            json_array_append_new(groups.get(), json_pack("{s:I,s:I,s:I}", "first", first,
                                                         "count", count, "completed", complete));
        }
    }
    return Json(json_pack("{s:s,s:I,s:I,s:o}", "hash", hash.c_str(), "total", total,
                         "completed", done, "groups", groups.release()));
}

Json filePage(Rpc& rpc, xmlrpc_value* args, const std::string& hash, int offset) {
    auto probes = rpc.array();
    rpc.addCall(probes.get(), "d.size_files", args);
    auto noTarget = target(rpc);
    rpc.addCall(probes.get(), "revival.padding_sizes.available", noTarget.get());
    auto request = rpc.array();
    rpc.append(request.get(), std::move(probes));
    const auto replies = rpc.call("system.multicall", request.get());
    const auto filesReply = rpc.item(replies.get(), 0);
    const auto size = rpc.number(rpc.item(filesReply.get(), 0).get());
    const auto paddingReply = rpc.item(replies.get(), 1);
    const bool padding = xmlrpc_value_type(paddingReply.get()) == XMLRPC_TYPE_ARRAY &&
                         rpc.number(rpc.item(paddingReply.get(), 0).get()) == 1;
    if (size < 0 || size > std::numeric_limits<int>::max()) throw Rejected{};
    const int count = static_cast<int>(size);
    const int first = std::min(offset, count);
    const int entries = std::min(pageSize, count - first);
    const auto fieldCount = std::count_if(fileFields.begin(), fileFields.end(), [padding](const Column& column) {
        return enabledColumn(column, false, padding);
    });
    auto rows = rpc.array();

    // f.multicall builds the full file table inside rTorrent before this
    // process can paginate it. Request only the individual fields we need.
    if (entries) {
        auto calls = rpc.array();
        for (int i = first; i < first + entries; ++i) {
            auto target = rpc.array();
            rpc.string(target.get(), hash + ":f" + std::to_string(i));
            for (const auto& column : fileFields)
                if (enabledColumn(column, false, padding)) rpc.addCall(calls.get(), column.command, target.get());
        }
        auto fields = rpc.array();
        rpc.append(fields.get(), std::move(calls));
        const auto reply = rpc.call("system.multicall", fields.get());
        if (rpc.count(reply.get()) != entries * fieldCount) throw Rejected{};
        unsigned index = 0;
        for (int i = 0; i < entries; ++i) {
            auto row = rpc.array();
            for (int field = 0; field < fieldCount; ++field) {
                const auto result = rpc.item(reply.get(), index++);
                rpc.append(row.get(), rpc.item(result.get(), 0));
            }
            rpc.append(rows.get(), std::move(row));
        }
    }
    return fromRows(rpc, rows.get(), fileFields, "files", hash, first, first, count, {}, padding);
}

Json detailRows(Rpc& rpc, xmlrpc_value* args, std::string_view action,
                const std::string& hash, int offset) {
    if (action == "files") return filePage(rpc, args, hash, offset);
    const bool trackers = action == "trackers";
    const auto columns = trackers ? trackerFields : peerFields;
    rpc.string(args, "");
    for (const auto& column : columns) rpc.string(args, column.command);
    const auto rows = rpc.call(trackers ? "t.multicall" : "p.multicall", args);
    return fromRows(rpc, rows.get(), columns, action.data(), hash, offset);
}

Json command(std::string_view action, int offset, const char* importOptions) {
    if (action == "add-file" || action == "inspect-file")
        return importFile(readInput(uploadLimit), options(importOptions), action == "inspect-file");
    Rpc rpc;
    auto args = rpc.array();
    if (action == "list") {
        Json runtime(json_object());
        summaryRuntime(runtime.get());
        const bool incremental = json_is_true(json_object_get(runtime.get(), "incremental_policy_supported"));
        const bool padding = json_is_true(json_object_get(runtime.get(), "padding_sizes_supported"));
        rpc.string(args.get(), "");
        rpc.string(args.get(), "main");
        for (const auto& column : torrentFields) {
            if (enabledColumn(column, incremental, padding)) rpc.string(args.get(), column.command);
        }
        const auto rows = rpc.call("d.multicall2", args.get());
        return fromRows(rpc, rows.get(), torrentFields, "torrents", "", offset, 0, -1,
                        std::move(runtime), padding);
    }

    const auto input = readInput(3072);
    Json body(json_loadb(input.data(), input.size(), JSON_REJECT_DUPLICATES, nullptr));
    if (!json_is_object(body.get())) throw Invalid{};
    const auto fields = json_object_size(body.get());
    if (action == "add" || action == "prepare-magnet") {
        const bool probe = action == "prepare-magnet";
        auto* completion = json_object_get(body.get(), "completion");
        auto* mode = json_object_get(body.get(), "mode");
        const bool automatic = probe && mode && field(mode) == "auto";
        if (automatic && json_is_true(json_object_get(body.get(), "start"))) {
            auto* directory = json_object_get(body.get(), "directory");
            if (fields != 4u + (directory ? 1u : 0u)) throw Invalid{};
            const auto policy = field(completion);
            if (policy != "standard" && policy != "full") throw Invalid{};
            std::string intent = policy == "full" ? "F" : "S";
            if (directory) {
                const auto path = field(directory);
                if (!safeRelativePath(path)) throw Destination{};
                // Keep user text out of rTorrent's command syntax.
                constexpr char digits[] = "0123456789ABCDEF";
                for (unsigned char c : path) {
                    intent += '%';
                    intent += digits[c >> 4];
                    intent += digits[c & 15];
                }
            }
            return importMagnet(field(json_object_get(body.get(), "magnet")), policy, true, true, intent);
        }
        if ((mode && !automatic) || fields != 1 + (automatic ? 1u : 0u) + (!probe && completion ? 1u : 0u))
            throw Invalid{};
        return importMagnet(field(json_object_get(body.get(), "magnet")),
                            completionPreference(completion), probe, automatic);
    }

    const auto rawHash = field(json_object_get(body.get(), "hash"));
    if (!hashValid(rawHash)) throw Invalid{};
    const auto hash = upperHex(rawHash);
    if (action == "apply-magnet" && fields == 2 && json_is_true(json_object_get(body.get(), "start")))
        return magnetAdmission(hash, {}, false, false, true);
    if (action == "inspect-magnet" || action == "apply-magnet")
        return magnetAdmission(hash, parseOptions(body.get(), true), action == "inspect-magnet");
    if (action == "remove" && json_is_true(json_object_get(body.get(), "cleanup"))) {
        auto* confirm = json_object_get(body.get(), "confirmation");
        if (fields != (confirm ? 3u : 2u) || (confirm && !hashValid(field(confirm)))) throw Invalid{};
        return cancelDownload(rpc, hash, confirm ? field(confirm) : std::string{});
    }
    rpc.string(args.get(), hash);
    if (action == "peers" || action == "files" || action == "trackers") {
        auto* start = json_object_get(body.get(), "offset");
        const auto startValue = json_integer_value(start);
        if (fields != (start ? 2u : 1u) ||
            (start && (!json_is_integer(start) || startValue < 0 || startValue > 1000000))) throw Invalid{};
        return detailRows(rpc, args.get(), action, hash, static_cast<int>(startValue));
    }
    if (action == "queue" || action == "file-priority") {
        const bool file = action == "file-priority";
        auto* priority = json_object_get(body.get(), "priority");
        const auto value = json_integer_value(priority);
        if (fields != (file ? 3u : 2u) || !json_is_integer(priority) || value < 0 || value > (file ? 2 : 3))
            throw Invalid{};
        if (file) {
            auto* index = json_object_get(body.get(), "index");
            const auto indexValue = json_integer_value(index);
            if (!json_is_integer(index) || indexValue < 0 || indexValue > 1000000) throw Invalid{};
            const auto count = rpc.number(rpc.call("d.size_files", args.get()).get());
            if (indexValue >= count || rpc.number(rpc.call("d.is_meta", args.get()).get())) throw Invalid{};
            auto fileArgs = rpc.array();
            rpc.string(fileArgs.get(), hash + ":f" + std::to_string(indexValue));
            rpc.integer(fileArgs.get(), value);
            rpc.call("f.priority.set", fileArgs.get());
            rpc.call("d.update_priorities", args.get());
        } else {
            rpc.integer(args.get(), value);
            rpc.call("d.priority.set", args.get());
        }
    } else {
        const bool confirmDownload = action == "resume" && fields == 2 &&
                                     json_is_true(json_object_get(body.get(), "confirm_download"));
        const bool retry = action == "resume" && fields == 2 &&
                           json_is_true(json_object_get(body.get(), "retry_metadata"));
        if (fields != 1 && !confirmDownload && !retry) throw Invalid{};
        if (action == "pieces") return pieceMap(rpc, args.get(), hash);
        ImportLock lock;
        if (action == "pause") rpc.call("d.stop", args.get());
        else if (action == "stop") {
            rpc.call("d.stop", args.get());
            rpc.call("d.close", args.get());
        } else if (retry) retryMetadata(rpc, hash);
        else if (action == "resume") resumeImport(rpc, hash, confirmDownload);
        else if (action == "remove") removeImport(rpc, hash);
        else if (action == "announce") rpc.call("d.tracker_announce", args.get());
        else {
            if (property(rpc, hash, "d.revival_metadata_only")) throw VerificationPending{};
            const auto hold = custom(rpc, hash, "revival_hold");
            if (!hold.empty() && hold != "verify") throw Protected{hold};
            // A read-only check can legitimately find fewer valid pieces than
            // it did before a reboot or after an external file change.
            if (hold == "verify") {
                if (!property(rpc, hash, "d.hashing"))
                    rpc.call("revival.verify_only.recheck", args.get());
            } else {
                rpc.call("d.check_hash", args.get());
            }
        }
    }
    return Json(json_pack("{s:b}", "accepted", true));
}

int error(int code, const char* key, const char* message, const std::string& hash = {}) {
    Json body(json_pack("{s:s,s:s}", "error", key, "message", message));
    if (!hash.empty()) json_object_set_new(body.get(), "hash", json_string(hash.c_str()));
    json_dumpf(body.get(), stdout, JSON_COMPACT);
    putchar('\n');
    return code;
}
} // namespace

int main(int argc, char** argv) {
    if (geteuid() != CONTROL_UID) return 3;
    if (geteuid() == 0 && (setgroups(0, nullptr) || setgid(PEER_GID) || setuid(PEER_UID)))
        return error(3, "rtorrent_unavailable", "Impossibile usare l’account locale rTorrent.");
    if (prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0))
        return error(3, "rtorrent_unavailable", "Impossibile limitare i privilegi di rTorrent.");
    const std::string_view action = argc >= 2 ? argv[1] : "";
    if (action == "watch-magnets" && argc == 3) return watchMagnets(argv[2]);
    if (action != "list" && action != "add" && action != "add-file" && action != "inspect-file" &&
        action != "prepare-magnet" && action != "inspect-magnet" && action != "apply-magnet" && action != "pause" &&
        action != "resume" && action != "remove" && action != "recheck" &&
        action != "peers" && action != "queue" && action != "files" && action != "trackers" &&
        action != "pieces" && action != "file-priority" && action != "announce" && action != "stop")
        return error(2, "invalid_request", "Operazione torrent non valida.");
    if (requiresPermit(action) && !revival_permit(&acquisition))
        return error(3, "storage_protection_active", "Nuove acquisizioni sospese dalla protezione storage.");
    try {
        int offset = 0;
        if (argc == 3 && action == "list") {
            std::string_view value(argv[2]);
            const auto end = value.data() + value.size();
            const auto conversion = std::from_chars(value.data(), end, offset);
            if (value.size() > 7 || conversion.ec != std::errc{} ||
                conversion.ptr != end || offset < 0 || offset > 1000000 || value.front() == '-')
                throw Invalid{};
        } else if (argc != 2 && !(argc == 3 && (action == "add-file" || action == "inspect-file"))) {
            throw Invalid{};
        }
        auto result = command(action, offset, argc == 3 && action != "list" ? argv[2] : nullptr);
        if (!result || json_dumpf(result.get(), stdout, JSON_COMPACT)) return 4;
        putchar('\n');
    } catch (const StorageChanged&) {
        return error(3, "storage_protection_active", "Autorizzazione storage cambiata.");
    } catch (const Invalid&) {
        return error(2, "invalid_request", action == "add" || action == "add-file" || action == "prepare-magnet"
                     ? "File .torrent o link magnet non valido." : "Dati torrent non validi.");
    } catch (const Unsupported&) {
        return error(2, "torrent_unsupported", "Questa versione di rTorrent richiede un torrent con metadati BitTorrent v1.");
    } catch (const Destination&) {
        return error(4, "torrent_destination", "La cartella di download configurata non è disponibile o non è scrivibile.");
    } catch (const NoTracker&) {
        return error(4, "torrent_no_tracker", "Serve un tracker nel torrent, oppure DHT attiva se il torrent non è privato.");
    } catch (const Duplicate& duplicate) {
        return error(4, "torrent_duplicate", "Il torrent è già presente nella coda.", duplicate.hash);
    } catch (const Collision& conflict) {
        return error(4, "torrent_path_conflict", "La destinazione condivide file con un’altra sessione.", conflict.hash);
    } catch (const Protected& protectedSession) {
        return error(4, "torrent_session_protected", "La sessione è bloccata dall’aggiornamento dei file.", protectedSession.hash);
    } catch (const VerificationPending&) {
        return error(4, "torrent_verification_pending", "La verifica deve concludersi e il download richiede conferma.");
    } catch (const CleanupUnavailable&) {
        return error(4, "torrent_cleanup_unavailable", "Nessun file eliminabile con certezza. Puoi rimuovere la sessione dalla coda.");
    } catch (const CleanupChanged&) {
        return error(4, "torrent_cleanup_changed", "Il download è cambiato. Controlla la coda prima di confermare.");
    } catch (const CleanupPartial&) {
        return error(4, "torrent_cleanup_partial", "Pulizia interrotta. Alcuni file potrebbero essere già stati eliminati. Controlla la cartella e la coda.");
    } catch (const ImportReview&) {
        return error(4, "torrent_import_review", "I file o le sessioni coinvolte sono cambiati. Aggiorna l’anteprima.");
    } catch (const Busy&) {
        return error(4, "torrent_import_busy", "È già in corso una modifica alla coda torrent.");
    } catch (const ExistingFiles&) {
        return error(4, "torrent_files_exist",
                     "La destinazione contiene già file. Scegli Riutilizza i file esistenti o un’altra cartella.");
    } catch (const NotLoaded& pending) {
        return error(4, "torrent_not_loaded", "rTorrent non ha confermato il caricamento. Controlla la coda prima di riprovare.", pending.hash);
    } catch (const Offline&) {
        return error(3, "rtorrent_unavailable", "Il servizio rTorrent gestito non è disponibile.");
    } catch (const Rejected&) {
        return error(4, "rtorrent_rejected", "rTorrent ha rifiutato la richiesta.");
    } catch (const std::exception&) {
        return error(4, "rtorrent_error", "Risposta di rTorrent non utilizzabile.");
    }
    return 0;
}
