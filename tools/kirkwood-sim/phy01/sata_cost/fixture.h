/* SPDX-License-Identifier: GPL-2.0-only */
/* Single CPU fixture in userspace, no hardware clock, MMIO or kernel code installed. */
static volatile unsigned clock_reads;
static __attribute__((noinline)) u32 stamp(void) { return ++clock_reads; }

#if PROFILE == 1
/* Standalone alternative. Two available chips fit the host field.
 * No global tag or opaque address. Bound the scratch space and every write. */
struct summary {
    u32 start, end, ordinal, chip, cause, pending, result;
    u32 count[4], mask[4], booked;
};
_Static_assert(sizeof(struct summary) == 64, "summary");
struct tag_cost { u32 ordinal, port, tag, duration; };
static volatile struct summary records[8];
static volatile struct tag_cost tags[32];
static unsigned seq, lost, tag_count, level;
static volatile unsigned setting;
static volatile struct summary *cur;
static void enter_irq(unsigned chip) {
    level = setting;
    if (!level) return;
    if (seq >= 8) { ++lost; level = 0; return; }
    cur = &records[seq];
    cur->start = stamp();
    cur->ordinal = ++seq;
    cur->chip = chip;
}
static void leave_irq(u32 cause, u32 pending, int handled) {
    if (!level) return;
    cur->cause = cause;
    cur->pending = pending;
    cur->result = handled;
    cur->end = stamp();
    cur->booked = seq;
    level = 0;
}
static void record_tag(u32 port, u32 tag, u32 begin) {
    u32 elapsed = stamp()-begin;
    if (tag_count >= 32) { ++lost; return; }
    tags[tag_count++] = (struct tag_cost){seq,port,tag,elapsed};
}
#elif PROFILE == 2
/* Same EDMA reply/enter/exit fields as S5. Emulate only the RAM append.
 * No ktime_get_ns, IRQ masking, locking, deadline, PID lookup or export. */
static volatile unsigned setting, emitted;
static volatile u32 slots[128][16];
static __attribute__((noinline)) void append(unsigned event, const u32 *args) {
    unsigned i = emitted++;
    assert(i < 128);
    slots[i][0] = stamp();
    slots[i][1] = slots[i][2] = 0;
    slots[i][3] = 5 | (event << 16);
    for (unsigned j=0; j<12; ++j) slots[i][4+j] = args[j];
}
#define PHY(g,e,...) do { if (setting) append(e,(const u32[12]){__VA_ARGS__}); } while(0)
#endif
