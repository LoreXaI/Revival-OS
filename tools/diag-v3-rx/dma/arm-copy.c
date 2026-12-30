/* Call the unchanged, position-independent cb128_copy words from the ARM object.
 * The final source position puts the end of the CPU prefix at a guard page. */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>

extern void cb128_copy(uint8_t *dst, const uint8_t *src, unsigned len);
enum { PAGE = 4096 };

int main(void)
{
    assert(sysconf(_SC_PAGESIZE) == PAGE);
    uint8_t *map = mmap(NULL, 4*PAGE, PROT_NONE, MAP_ANONYMOUS|MAP_PRIVATE, -1, 0);
    assert(map != MAP_FAILED);
    uint8_t *buf = map+PAGE;
    assert(!mprotect(buf, 2*PAGE, PROT_READ|PROT_WRITE));
    for (unsigned i = 0; i < 2*PAGE; i++)
        buf[i] = (i*37 + i/7) & 255;
    assert(!mprotect(buf, 2*PAGE, PROT_READ));

    _Alignas(32) uint8_t out[192], expected[192];
    unsigned cases = 0;
    for (unsigned count = 20; count <= 128; count++) {
        unsigned prefix = (count+31) & ~31U;
        for (unsigned offset = 0; offset <= PAGE; offset += 32) {
            uint8_t *base = buf + (offset == PAGE ? 2*PAGE-prefix : offset);
            memset(out, 0x5a, sizeof(out));
            memset(expected, 0x5a, sizeof(expected));
            for (unsigned i = 2; i < count-4; i++)
                expected[32+i] = base[i];
            cb128_copy(out+34,base+2,count-6);
            assert(!memcmp(out, expected, sizeof(expected)));
            cases++;
        }
    }
    assert(!munmap(map, 4*PAGE));
    printf("%u\n", cases);
}
