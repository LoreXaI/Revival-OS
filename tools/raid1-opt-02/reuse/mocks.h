/* Sequential host doubles. GFP bit values and layouts are symbolic. */
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifdef NDEBUG
#error "Run the fixture with assertions enabled"
#endif

typedef unsigned gfp_t;
enum {
    GFP_KERNEL = 3, GFP_NOIO = 1, __GFP_DIRECT_RECLAIM = 1, __GFP_IO = 2,
    __GFP_NOMEMALLOC = 4, __GFP_NORETRY = 8, __GFP_NOWARN = 16, __GFP_ZERO = 32
};
typedef void *(mempool_alloc_t)(gfp_t, void *);
typedef void (mempool_free_t)(void *, void *);
typedef int wait_queue_entry_t;
typedef struct {
    int curr_nr, min_nr, lock, wait;
    void **elements;
    void *pool_data;
    mempool_alloc_t *alloc;
    mempool_free_t *free;
} mempool_t;

#define mempool_init mempool_init_noprof
#define mempool_alloc mempool_alloc_noprof
#define mempool_initialized(pool) ((pool)->elements != NULL)
#define NUMA_NO_NODE -1
#define EXPORT_SYMBOL(a)
#define spin_lock_init(a) (*(a) = 0)
#define spin_lock_irqsave(a, f) do { assert(*(a) == 0); *(a) = 1; (f) = 123; } while (0)
#define spin_unlock_irqrestore(a, f) do { assert(*(a) == 1 && (f) == 123); *(a) = 0; } while (0)
#define init_waitqueue_head(a) (*(a) = 0)
#define init_wait(a) (*(a) = 0)
#define prepare_to_wait(a, b, c) assert(*(b) == 0)
#define finish_wait(a, b) assert(*(b) == 0)
#define io_schedule_timeout(a) abort()
#define wake_up(a)
#define poison_element(a, b)
#define kasan_poison_element(a, b) true
#define kasan_unpoison_element(a, b)
#define check_element(a, b)
#define kmemleak_update_trace(a)
#define smp_wmb()
#define smp_rmb()
#define might_alloc(a)
#define might_sleep()
#define VM_WARN_ON_ONCE(a) assert(!(a))
#define BUG_ON(a) assert(!(a))
#define likely(x) (x)
#define unlikely(x) (x)
#define READ_ONCE(x) (x)
#define IS_ENABLED(x) (x)

static bool CONFIG_ARM = true;
#define PAGE_SIZE 4096
struct mddev {
    int raid_disks, degraded, cluster, bitmap, gendisk;
    unsigned recovery;
};
struct pool_info { struct mddev *mddev; int raid_disks; };
struct r1conf {
    struct mddev *mddev;
    struct pool_info *poolinfo;
    mempool_t r1buf_pool;
};
struct bio { void *bi_private; int status; };
struct r1bio { void *master_bio; struct bio *bios[]; };
struct page { int refs; };
enum {
    MD_RECOVERY_SYNC, MD_RECOVERY_REQUESTED, MD_RECOVERY_CHECK,
    MD_RECOVERY_INTR, MD_RECOVERY_ERROR, MD_RECOVERY_RECOVER, MD_RECOVERY_RESHAPE
};
#define test_bit(bit, field) ((*(field) >> (bit)) & 1)
#define mddev_is_clustered(md) ((md)->cluster)

static int allocs, fail_at, stop_at, live_pages, live_objs;
static struct mddev *cancel_md;

static void *allocate(size_t bytes)
{
    ++allocs;
    if (allocs == stop_at)
        cancel_md->recovery |= 1u << MD_RECOVERY_INTR;
    if (allocs == fail_at)
        return NULL;
    void *p = calloc(1, bytes);
    assert(p);
    ++live_objs;
    return p;
}

static void kfree(void *p)
{
    if (p) {
        free(p);
        --live_objs;
        assert(live_objs >= 0);
    }
}

#define kzalloc(n, g) allocate(n)
#define kmalloc_array(a, b, g) allocate((a) * (b))
#define kmalloc_array_node(a, b, g, n) allocate((a) * (b))
#define bio_kmalloc(a, g) allocate(sizeof(struct bio))
#define bio_init(a, b, c, d, e)
#define bio_uninit(a)
#define bio_reset(a, b, c) memset(a, 0, sizeof(*(a)))

static struct page *page_new(void)
{
    struct page *p = allocate(sizeof(*p));
    if (p) {
        p->refs = 1;
        ++live_pages;
    }
    return p;
}
#define alloc_page(g) page_new()

static void get_page(struct page *p)
{
    assert(p->refs > 0);
    p->refs++;
}

static void put_page(struct page *p)
{
    assert(p->refs > 0);
    if (!--p->refs) {
        --live_pages;
        kfree(p);
    }
}
