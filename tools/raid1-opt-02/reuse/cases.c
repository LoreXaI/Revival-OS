/* Per buffer: one r1bio, one array of resync_pages, four BIOs and 64 pages. */
enum {
    ALLOC_BUF = 1 + 1 + 4 + 64,
    BASE = 1 + 32 * ALLOC_BUF,
    FULL = 2 + 64 * ALLOC_BUF,
    CHECK = (1 << MD_RECOVERY_SYNC) | (1 << MD_RECOVERY_REQUESTED) | (1 << MD_RECOVERY_CHECK)
};
static struct mddev md;
static struct pool_info pi;
static struct r1conf conf;

static void reset(int fail, int interrupt)
{
    assert(!live_objs && !live_pages);
    md = (struct mddev){.raid_disks = 2, .gendisk = 1, .recovery = CHECK};
    pi = (struct pool_info){.raid_disks = 4, .mddev = &md};
    conf = (struct r1conf){.poolinfo = &pi, .mddev = &md};
    cancel_md = &md;
    allocs = 0;
    fail_at = fail;
    stop_at = interrupt;
}

static void release(void)
{
    mempool_exit(&conf.r1buf_pool);
    assert(!live_objs && !live_pages);
    assert(!conf.r1buf_pool.curr_nr && !conf.r1buf_pool.elements);
}

static void allocation_failures(void)
{
    /* The final iteration allows all allocations to succeed. */
    for (int i = 1; i <= FULL + 1; i++) {
        reset(i, 0);
        int e = init_resync(&conf);
        if (i <= BASE) {
            assert(e == -ENOMEM && !conf.r1buf_pool.elements);
        } else {
            bool vector_failed = (i == BASE + 1);
            int n = vector_failed ? 32 : 32 + (i - BASE - 2) / ALLOC_BUF;
            assert(!e);
            assert(conf.r1buf_pool.curr_nr == n && live_pages == n * 64);
            assert(conf.r1buf_pool.min_nr == (vector_failed ? 32 : 64));
        }
        assert(allocs == (i <= FULL ? i : FULL));
        release();
    }
    printf("init failures %d + grow failures %d + full success 1, all mock objects released\n",
           BASE, FULL - BASE);
}

static void exercise_borrow(void)
{
    struct r1bio *b[40];
    mempool_t *p = &conf.r1buf_pool;
    int surplus = p->curr_nr - 32;
    int before = allocs;

    for (int i = 0; i < 40; i++) {
        b[i] = raid1_alloc_init_r1buf(&conf);
        assert(p->curr_nr >= 32);
        for (int j = 0; j < i; j++)
            assert(b[i] != b[j]);
        if (i < surplus)
            assert(allocs == before);
        for (int j = 0; j < 4; j++) {
            struct bio *bio = b[i]->bios[j];
            assert(!bio->status);
            bio->status = 1;
            struct resync_pages *rp = get_resync_pages(bio);
            assert(rp->raid_bio == b[i]);
            for (int k = 0; k < 16; k++)
                assert(rp->pages[k]->refs == 1);
        }
    }
    assert(p->curr_nr == 32);
    fail_at = allocs + 7; /* First data page in the native fallback. */
    struct r1bio *reserve = raid1_alloc_init_r1buf(&conf);
    assert(p->curr_nr == 31);
    mempool_free(reserve, p);
    for (int i = 0; i < 40; i++)
        mempool_free(b[i * 7 % 40], p);
    assert(p->curr_nr == p->min_nr);
    for (int i = 0; i < 128; i++) {
        struct r1bio *x = raid1_alloc_init_r1buf(&conf);
        for (int j = 0; j < 4; j++) {
            assert(!x->bios[j]->status);
            x->bios[j]->status = 2;
        }
        mempool_free(x, p);
    }
}

static void eligibility(void)
{
    for (int i = 0; i <= 127; i++) {
        reset(0, 0);
        md.recovery = i;
        assert(raid1_check_reuse(&md) == (i == CHECK));
        assert(!init_resync(&conf));
        int buffers = i == CHECK ? 64 : 32;
        assert(conf.r1buf_pool.curr_nr == buffers);
        assert(live_pages == buffers * (test_bit(MD_RECOVERY_REQUESTED, &md.recovery) ? 64 : 16));
        release();
    }
    reset(0, 0);
    CONFIG_ARM = false;
    assert(!raid1_check_reuse(&md));
    CONFIG_ARM = true;
    md.raid_disks = 3;
    assert(!raid1_check_reuse(&md));
    md.raid_disks = 2;
    md.bitmap = 1;
    assert(!raid1_check_reuse(&md));
    md.bitmap = 0;
    md.cluster = 1;
    assert(!raid1_check_reuse(&md));
    md.cluster = 0;
    md.degraded = 1;
    assert(!raid1_check_reuse(&md));
    md.degraded = 0;
    md.gendisk = 0;
    assert(!raid1_check_reuse(&md));
    puts("128 flag combinations and six topology/architecture exclusions ok");
}

static void interrupt_growth(void)
{
    reset(0, BASE);
    assert(!init_resync(&conf));
    assert(conf.r1buf_pool.curr_nr == 32);
    release();
    reset(0, BASE + 1);
    assert(!init_resync(&conf));
    assert(conf.r1buf_pool.curr_nr == 64 && !raid1_check_reuse(&md));
    puts("interrupt before growth => 32, at vector growth => 64 (no early stop), release all");
    release();
}

static void two_borrowers_counterexample(void)
{
    reset(0, 0);
    assert(!init_resync(&conf));
    struct r1bio *b[33];
    for (int i = 0; i < 31; i++)
        b[i] = raid1_alloc_init_r1buf(&conf);
    /* Both hypothetical borrowers evaluate the guard before either removes an element. */
    bool first = conf.r1buf_pool.curr_nr > 32;
    bool second = conf.r1buf_pool.curr_nr > 32;
    assert(first && second);
    b[31] = mempool_alloc_preallocated(&conf.r1buf_pool);
    b[32] = mempool_alloc_preallocated(&conf.r1buf_pool);
    assert(conf.r1buf_pool.curr_nr == 31);
    for (int i = 0; i < 33; i++)
        mempool_free(b[i], &conf.r1buf_pool);
    release();
    puts("counterfactual two simultaneous observers at 33 => 31, no extension to multiple borrowers");
}

static void two_pools(void)
{
    reset(0, 0);
    assert(!init_resync(&conf));
    struct mddev other_md = md;
    struct pool_info other_pi = {.raid_disks = 4, .mddev = &other_md};
    struct r1conf other = {.poolinfo = &other_pi, .mddev = &other_md};
    assert(!init_resync(&other) && live_pages == 8192);
    struct r1bio *pending[31], *foreign;
    for (int i = 0; i < 31; i++)
        pending[i] = raid1_alloc_init_r1buf(&conf);
    foreign = raid1_alloc_init_r1buf(&other);
    md.recovery |= 1u << MD_RECOVERY_INTR;
    assert(!raid1_check_reuse(&md) && raid1_check_reuse(&other_md));
    assert(conf.r1buf_pool.curr_nr == 33 && other.r1buf_pool.curr_nr == 63);
    for (int i = 0; i < 31; i++)
        mempool_free(pending[30-i], &conf.r1buf_pool);
    mempool_exit(&conf.r1buf_pool);
    assert(live_pages == 4096 && other.r1buf_pool.curr_nr == 63);
    mempool_free(foreign, &other.r1buf_pool);
    mempool_exit(&other.r1buf_pool);
    assert(!live_pages && !live_objs);
    md.recovery = CHECK;
    assert(!init_resync(&conf) && live_pages == 4096);
    release();
    puts("two independent arrays, interrupt first with 31 outstanding, drain + teardown + restart ok");
}

int main(void)
{
    assert(RESYNC_DEPTH == 32 && RESYNC_PAGES == 16);
    allocation_failures();
    for (int i = 32; i <= 64; i++) {
        reset(3 + ALLOC_BUF * i, 0);
        assert(!init_resync(&conf));
        assert(conf.r1buf_pool.curr_nr == i);
        fail_at = 0;
        exercise_borrow();
        release();
    }
    puts("fill 32..64, 40 outstanding each, fallback reserve 32->31, permuted returns, 128 resets ok");
    eligibility();
    interrupt_growth();
    two_borrowers_counterexample();
    two_pools();
    return 0;
}
