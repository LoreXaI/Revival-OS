/* Exercise a synthetic four-MiB torrent piece with the observed segment sizes. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <sys/mman.h>
#include <sys/time.h>
#include <openssl/sha.h>

#include "af-alg-sha1.h"

enum {
    ORDINARY = 85024,
    PADDING = 4109280,
    PIECE = ORDINARY + PADDING,
    PAGE = 4096,
    ITERATIONS = 8,
    PACKED_PADDING_OFFSET = ORDINARY % PAGE,
    ALIGNMENT_GAP = PAGE - PACKED_PADDING_OFFSET,
    BLOCK_CUT_EXTRA = (64 - ORDINARY % 64) % 64,
};

static const unsigned char expected[SHA1_BYTES] = {
    0xa9, 0x75, 0xde, 0x12, 0x58, 0xdf, 0x45, 0xbb, 0x4a, 0x2f,
    0xda, 0xc0, 0xe3, 0x04, 0x06, 0x51, 0xd3, 0x3a, 0x9d, 0xe4,
};

struct scenario {
    const char *name;
    bool file_first;
    bool shared_padding;
    bool write_padding;
    bool software_first;
    bool packed;
    bool single_send;
    size_t ordinary_offset;
    size_t padding_offset;
    size_t gap;
    size_t cut_extra;
};

struct piece {
    unsigned char *first_mapping;
    unsigned char *second_mapping;
    unsigned char *ordinary;
    unsigned char *padding;
    size_t first_extent;
    size_t second_extent;
    size_t cut;
};

static void release_piece(struct piece *piece)
{
    if (piece->first_mapping != MAP_FAILED)
        munmap(piece->first_mapping, piece->first_extent);
    if (piece->second_mapping != MAP_FAILED)
        munmap(piece->second_mapping, piece->second_extent);
}

static unsigned char *map_ordinary(bool file_backed, size_t length)
{
    if (!file_backed)
        return mmap(NULL, length, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);

    /* memfd is tmpfs-backed and creates no filesystem path. */
    int fd = memfd_create("revival-cesa-piece", MFD_CLOEXEC);
    if (fd < 0)
        return MAP_FAILED;
    unsigned char *mapping = MAP_FAILED;
    if (ftruncate(fd, length) == 0)
        mapping = mmap(NULL, length, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    int saved = errno;
    close(fd);
    errno = saved;
    return mapping;
}

static int create_piece(const struct scenario *scenario, struct piece *piece)
{
    piece->first_mapping = MAP_FAILED;
    piece->second_mapping = MAP_FAILED;
    piece->cut = ORDINARY + scenario->cut_extra;
    if (scenario->packed) {
        piece->first_extent = scenario->ordinary_offset + PIECE + scenario->gap;
        piece->first_mapping = map_ordinary(false, piece->first_extent);
        if (piece->first_mapping == MAP_FAILED)
            return -1;
        piece->ordinary = piece->first_mapping + scenario->ordinary_offset;
        piece->padding = piece->ordinary + piece->cut + scenario->gap;
    } else {
        piece->first_extent = scenario->ordinary_offset + piece->cut;
        piece->first_mapping = map_ordinary(scenario->file_first, piece->first_extent);
        if (piece->first_mapping == MAP_FAILED)
            return -1;
        piece->ordinary = piece->first_mapping + scenario->ordinary_offset;
        piece->second_extent = scenario->padding_offset + PIECE - piece->cut;
        int flags = MAP_ANONYMOUS | (scenario->shared_padding ? MAP_SHARED : MAP_PRIVATE);
        piece->second_mapping = mmap(NULL, piece->second_extent, PROT_READ | PROT_WRITE, flags, -1, 0);
        if (piece->second_mapping == MAP_FAILED)
            return -1;
        piece->padding = piece->second_mapping + scenario->padding_offset;
    }

    for (size_t i = 0; i < ORDINARY; ++i)
        piece->ordinary[i] = (unsigned char)(i * 29 + (i >> 8));
    if (scenario->write_padding) {
        memset(piece->ordinary + ORDINARY, 0, scenario->cut_extra);
        memset(piece->padding, 0, PIECE - piece->cut);
    }

    if (mprotect(piece->first_mapping, piece->first_extent, PROT_READ) != 0)
        return -1;
    if (piece->second_mapping != MAP_FAILED && mprotect(piece->second_mapping, piece->second_extent, PROT_READ) != 0)
        return -1;
    return 0;
}

static int padding_resident(const struct piece *piece)
{
    unsigned char resident[PIECE / PAGE + 1];
    size_t offset = (uintptr_t)piece->padding & (PAGE - 1);
    size_t span = offset + PIECE - piece->cut;
    size_t pages = (span + PAGE - 1) / PAGE;
    if (mincore(piece->padding - offset, span, resident) != 0)
        return -1;
    int count = 0;
    for (size_t i = 0; i < pages; ++i)
        count += resident[i] & 1;
    return count;
}

static bool software_sha1(const struct piece *piece, unsigned char output[SHA1_BYTES])
{
    SHA_CTX state;
    return SHA1_Init(&state) && SHA1_Update(&state, piece->ordinary, piece->cut) &&
        SHA1_Update(&state, piece->padding, PIECE - piece->cut) && SHA1_Final(output, &state);
}

static int hardware_sha1(int transform, const struct scenario *scenario,
                         const struct piece *piece, unsigned char output[SHA1_BYTES])
{
    int operation = accept4(transform, NULL, NULL, SOCK_CLOEXEC);
    if (operation < 0)
        return errno;

    const struct timeval timeout = { .tv_sec = 2 };
    int error = 0;
    if (setsockopt(operation, SOL_SOCKET, SO_SNDTIMEO, &timeout, sizeof(timeout)) != 0 ||
        setsockopt(operation, SOL_SOCKET, SO_RCVTIMEO, &timeout, sizeof(timeout)) != 0) {
        error = errno;
    } else if (scenario->single_send) {
        if (af_alg_sha1_send(operation, piece->ordinary, PIECE, 0) != 0)
            error = errno;
    } else if (af_alg_sha1_send(operation, piece->ordinary, piece->cut, 1) != 0 ||
               af_alg_sha1_send(operation, piece->padding, PIECE - piece->cut, 0) != 0) {
        error = errno;
    }
    if (!error && af_alg_sha1_receive(operation, output) != 0)
        error = errno;
    close(operation);
    return error;
}

static int run_scenario(int transform, const struct scenario *scenario)
{
    unsigned int ordinary_mod = 0, padding_mod = 0;
    unsigned int hardware_errors = 0, hardware_mismatch = 0, software_mismatch = 0, hash_disagreement = 0;
    unsigned int residency_errors = 0;
    int first_error = 0, min_residency = PIECE / PAGE + 1, max_residency = -1;

    for (unsigned int attempt = 0; attempt < ITERATIONS; ++attempt) {
        struct piece piece;
        if (create_piece(scenario, &piece) != 0) {
            int error = errno;
            release_piece(&piece);
            fprintf(stderr, "scenario=%s create_errno=%d\n", scenario->name, error);
            return -1;
        }
        ordinary_mod = (uintptr_t)piece.ordinary & (PAGE - 1);
        padding_mod = (uintptr_t)piece.padding & (PAGE - 1);

        unsigned char software[SHA1_BYTES], hardware[SHA1_BYTES];
        bool software_ok = false;
        if (scenario->software_first)
            software_ok = software_sha1(&piece, software);
        int resident = padding_resident(&piece);
        int error = hardware_sha1(transform, scenario, &piece, hardware);
        if (!scenario->software_first)
            software_ok = software_sha1(&piece, software);
        release_piece(&piece);

        if (resident < 0) {
            ++residency_errors;
        } else {
            if (resident < min_residency) min_residency = resident;
            if (resident > max_residency) max_residency = resident;
        }
        if (!software_ok || memcmp(software, expected, SHA1_BYTES) != 0)
            ++software_mismatch;
        if (error) {
            ++hardware_errors;
            if (!first_error) first_error = error;
        } else {
            hardware_mismatch += memcmp(hardware, expected, SHA1_BYTES) != 0;
            hash_disagreement += software_ok && memcmp(hardware, software, SHA1_BYTES) != 0;
        }
    }

    printf("layout=%s iterations=%u sends=%u order=%s first_bytes=%zu second_bytes=%zu "
           "ordinary_offset4k=%u padding_offset4k=%u "
           "padding_resident_min=%d padding_resident_max=%d residency_errors=%u driver_errors=%u first_errno=%d "
           "driver_mismatches=%u software_mismatches=%u disagreements=%u\n",
           scenario->name, ITERATIONS, scenario->single_send ? 1 : 2,
           scenario->software_first ? "software-first" : "driver-first", (size_t)ORDINARY + scenario->cut_extra,
           (size_t)PADDING - scenario->cut_extra, ordinary_mod, padding_mod,
           max_residency < 0 ? -1 : min_residency, max_residency, residency_errors, hardware_errors, first_error,
           hardware_mismatch, software_mismatch, hash_disagreement);
    fflush(stdout);
    return hardware_errors || software_mismatch || residency_errors ? -1 : 0;
}

int main(int argc, char **argv)
{
    const char *driver = argc == 2 ? argv[1] : "mv-sha1";
    if (argc > 2 || !*driver || strchr(driver, '\n') || strchr(driver, ' ')) {
        fprintf(stderr, "usage: %s [AF_ALG driver]\n", argv[0]);
        return 2;
    }
    if (sysconf(_SC_PAGESIZE) != PAGE) {
        fprintf(stderr, "4 KiB pages required by the fixture layout\n");
        return 2;
    }
    int transform = af_alg_sha1_open(driver);
    if (transform < 0) {
        perror(driver);
        return 1;
    }
    const struct scenario scenarios[] = {
        { .name = "tmpfs-shared-fresh", .file_first = true, .shared_padding = true },
        { .name = "tmpfs-shared-software-first", .file_first = true, .shared_padding = true, .software_first = true },
        { .name = "tmpfs-shared-written", .file_first = true, .shared_padding = true, .write_padding = true },
        { .name = "tmpfs-private-written", .file_first = true, .write_padding = true },
        { .name = "private-aligned-written", .write_padding = true },
        { .name = "private-separated-offset3104", .write_padding = true, .padding_offset = PACKED_PADDING_OFFSET },
        { .name = "private-contiguous-gap992", .write_padding = true, .packed = true, .gap = ALIGNMENT_GAP },
        { .name = "private-packed-shift992", .write_padding = true, .packed = true, .ordinary_offset = ALIGNMENT_GAP },
        { .name = "private-aligned-cut64", .write_padding = true, .cut_extra = BLOCK_CUT_EXTRA },
        { .name = "private-packed-written", .write_padding = true, .packed = true },
        { .name = "private-packed-single-send", .write_padding = true, .packed = true, .single_send = true },
    };
    printf("driver=%s ordinary_bytes=%u padding_bytes=%u total_bytes=%u repetitions_per_layout=%u\n",
           driver, ORDINARY, PADDING, PIECE, ITERATIONS);
    int status = 0;
    for (size_t i = 0; i < sizeof(scenarios) / sizeof(scenarios[0]); ++i)
        if (run_scenario(transform, &scenarios[i]) != 0)
            status = 1;
    close(transform);
    return status;
}
