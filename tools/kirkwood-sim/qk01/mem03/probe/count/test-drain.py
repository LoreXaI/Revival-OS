#!/usr/bin/env python3
"""Verify the extracted drain accounting with synthetic callback timelines."""

from pathlib import Path
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parent
HEADER = r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

typedef uint64_t u64;
#define WAIT_MS 500
#define DMA_COMPLETE 0
#define min(a, b) ((a) < (b) ? (a) : (b))
#define max(a, b) ((a) > (b) ? (a) : (b))
static unsigned long jiffies;
static unsigned long msecs_to_jiffies(unsigned int msecs) { return msecs; }
static unsigned int waits, fails_wait, fails_status;
static u64 clock;
static u64 ktime_get_ns(void) { return ++clock; }
struct xl_transfer {
    unsigned int done;
    int cookie;
    u64 cb_ns, submitted, returned;
};
static struct {
    void *chan;
    struct xl_transfer wave[8];
} job;
struct xl_result {
    bool held;
    unsigned int callbacks, completed, peak_pending_at_return, early_waves;
    unsigned int pending_at_last_return[9];
    u64 submit_to_cb_ns, drain_ns, qd2_pending_ns;
};

static void dma_async_issue_pending(void *channel)
{
    assert(channel == job.chan);
}

static bool wait_for_completion_timeout(unsigned int *slot, unsigned long timeout)
{
    assert(timeout && *slot == ++waits);
    return *slot != fails_wait;
}

static int dma_async_is_tx_complete(void *channel, int cookie, void *a, void *b)
{
    assert(channel == job.chan && !a && !b);
    return cookie == (int)fails_status ? -1 : DMA_COMPLETE;
}
"""

TEST = r"""
static struct xl_result wave(u64 first_callback, u64 last_callback,
                             unsigned int fail_wait, unsigned int fail_status,
                             int error)
{
    struct xl_result result = {0};
    waits = 0;
    fails_wait = fail_wait;
    fails_status = fail_status;
    clock = 200;
    job.wave[0] = (struct xl_transfer){1, 1, first_callback, 10, 20};
    job.wave[1] = (struct xl_transfer){2, 2, last_callback, 40, 50};
    assert(drain(&result, 2) == error);
    assert(result.held == !!error);
    if (error) {
        assert(!result.qd2_pending_ns && !result.drain_ns);
        for (unsigned int i = 0; i < 9; i++)
            assert(!result.pending_at_last_return[i]);
    } else {
        assert(result.callbacks == 2 && result.completed == 2 && result.drain_ns == 1);
        assert(result.submit_to_cb_ns == first_callback + last_callback - 50);
    }
    return result;
}

int main(void)
{
    struct xl_result r;
    r = wave(30, 60, 0, 0, 0);
    assert(r.early_waves == 1 && r.pending_at_last_return[1] == 1 && !r.qd2_pending_ns);
    r = wave(45, 80, 0, 0, 0);
    assert(!r.early_waves && r.peak_pending_at_return == 1 && !r.qd2_pending_ns);
    r = wave(70, 90, 0, 0, 0);
    assert(r.peak_pending_at_return == 2 && r.pending_at_last_return[2] == 1 &&
           r.qd2_pending_ns == 20);
    r = wave(90, 60, 0, 0, 0);
    assert(r.pending_at_last_return[2] == 1 && r.qd2_pending_ns == 10);
    r = wave(50, 50, 0, 0, 0);
    assert(r.pending_at_last_return[0] == 1 && !r.qd2_pending_ns);
    r = wave(70, 90, 2, 0, -ETIMEDOUT);
    assert(r.callbacks == 1 && r.completed == 1);
    r = wave(70, 90, 0, 2, -EIO);
    assert(r.callbacks == 2 && r.completed == 1);
    puts("PASS 7 drain timelines");
}
"""


def main():
    code = (ROOT / "xor_lab_v3_count.c").read_text()
    drain = "static int drain(" + code.split("static int drain(", 1)[1].split(
        "\nstatic int run_wave(", 1)[0]
    with tempfile.TemporaryDirectory(prefix="drain-host-", dir=ROOT) as folder:
        source = Path(folder) / "test.c"
        binary = Path(folder) / "test"
        source.write_text(HEADER + drain + TEST)
        subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                        "-fsanitize=undefined", "-fno-sanitize-recover=all",
                        str(source), "-o", str(binary)], check=True)
        subprocess.run([binary], check=True)


if __name__ == "__main__":
    main()
