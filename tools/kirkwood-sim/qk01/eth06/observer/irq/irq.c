// SPDX-License-Identifier: GPL-3.0-or-later
/* ETH-06 IRQ sampler for the single-CPU eth0 profile.
 * The unchanged host monitor owns pacing, baselines, limits and cancellation.
 * Link with -DIRQ_EMBED to call guard_irq(argc-1, argv+1) from a dispatcher. */
#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <inttypes.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#ifdef IRQ_FIXTURE
#define PROC "proc"
#ifndef IRQ_FIXTURE_PID
#define IRQ_FIXTURE_PID 407L
#endif
#define SELF ((long)IRQ_FIXTURE_PID)
#else
#define PROC "/proc"
#define SELF ((long)getpid())
#endif

static bool decimal(const char *s, uint64_t *value)
{
    if (!s || !*s || s[strspn(s, "0123456789")]) return false;
    errno = 0;
    uintmax_t n = strtoumax(s, NULL, 10);
    if (errno || n > UINT64_MAX) return false;
    *value = n;
    return true;
}

/* Return 1 for a complete line, 0 at clean EOF, -1 on any other input. */
static int line(FILE *f, char *buf, int size)
{
    if (!fgets(buf, size, f)) return feof(f) && !ferror(f) ? 0 : -1;
    char *end = strchr(buf, '\n');
    if (!end || ferror(f)) return -1;
    *end = 0;
    return 1;
}

static char *word(char **text)
{
    char *token = *text + strspn(*text, " \t");
    char *end = token + strcspn(token, " \t");
    *text = end;
    if (*end) {
        *end = 0;
        ++*text;
    }
    return *token ? token : NULL;
}

static bool single(FILE *f, char *buf, int size)
{
    char tail[2];
    bool ok = line(f, buf, size) == 1 && line(f, tail, sizeof(tail)) == 0;
    return !fclose(f) && ok;
}

static bool anchor(uint64_t *start)
{
    FILE *f = fopen(PROC "/self/stat", "r");
    if (!f) return false;
    char buf[2048], *p = buf;
    if (!single(f, buf, sizeof(buf))) return false;
    uint64_t pid;
    if (!decimal(word(&p), &pid) || pid <= 1 || pid > 999999999 || pid != (uint64_t)SELF)
        return false;
    char *end = strrchr(p, ')');
    if (*p != '(' || !end || end[1] != ' ') return false;
    p = end + 2;
    for (unsigned field = 3; field < 22; field++)
        if (!word(&p)) return false;
    return decimal(word(&p), start) && *start && *start < UINT64_C(10000000000000000000);
}

static bool centiseconds(const char *s)
{
    if (!s) return false;
    size_t i = strspn(s, "0123456789");
    return i && i <= 18 && s[i] == '.' && strspn(s+i+1, "0123456789") == 2 && !s[i+3];
}

static bool uptime(char buf[128])
{
    FILE *f = fopen(PROC "/uptime", "r");
    if (!f || !single(f, buf, 128)) return false;
    char *p = buf;
    return word(&p) == buf && centiseconds(buf) &&
        centiseconds(word(&p)) && !word(&p);
}

static bool interrupts(const char *vector, uint64_t *count)
{
    FILE *f = fopen(PROC "/interrupts", "r");
    if (!f) return false;
    char buf[1024], *p = buf;
    bool found = false;
    int rc = line(f, buf, sizeof(buf));
    char *first = rc == 1 ? word(&p) : NULL;
    if (!first || strcmp(first, "CPU0") || word(&p)) goto fail;
    while ((rc = line(f, buf, sizeof(buf))) == 1) {
        p = buf;
        char *id = word(&p);
        if (!id || strcmp(id, vector)) continue;
        char *number = word(&p), *last = NULL, *field;
        while ((field = word(&p))) last = field;
        if (found || !last || strcmp(last, "eth0") || !decimal(number, count)) goto fail;
        found = true;
    }
    return !fclose(f) && rc == 0 && found;
fail:
    fclose(f);
    return false;
}

static bool spurious(const char *path, uint64_t v[3])
{
    const char *labels[] = {"count", "unhandled", "last_unhandled"};
    FILE *f = fopen(path, "r");
    if (!f) return false;
    char buf[128];
    for (unsigned i = 0; i < 3; i++) {
        char *p = buf;
        if (line(f, buf, sizeof(buf)) != 1) goto fail;
        char *label = word(&p);
        if (!label || strcmp(label, labels[i]) || !decimal(word(&p), &v[i])) goto fail;
        if (i == 2) {
            char *unit = word(&p);
            if (!unit || strcmp(unit, "ms")) goto fail;
        }
        if (word(&p)) goto fail;
    }
    if (line(f, buf, sizeof(buf)) != 0) goto fail;
    return !fclose(f);
fail:
    fclose(f);
    return false;
}

int guard_irq(int argc, char **argv)
{
    uint64_t vector, start;
    if (argc != 3 || strcmp(argv[0], "irq") || !decimal(argv[1], &vector) ||
        vector > 0xffffffffu || strlen(argv[1]) > 10 || (argv[1][0] == '0' && argv[1][1]) ||
        strlen(argv[2]) != 64 || strspn(argv[2], "0123456789abcdef") != 64) return 2;
    if (!anchor(&start)) return 1;
    char seq[32], id[12], path[80];
    snprintf(id, sizeof(id), "%s:", argv[1]);
    snprintf(path, sizeof(path), PROC "/irq/%s/spurious", argv[1]);
    uint64_t previous = 0;
    int rc;
    while ((rc = line(stdin, seq, sizeof(seq))) == 1) {
        uint64_t n, irq = 0, v[3];
        char up[128];
        if (seq[0] == '0' || strlen(seq) > 20 || !decimal(seq, &n) ||
            previous == UINT64_MAX || n != previous + 1) return 2;
        previous = n;
        const char *failed = !uptime(up) ? "uptime" :
            !interrupts(id, &irq) ? "interrupts" : !spurious(path, v) ? "spurious" : NULL;
        if (n == 1 && printf("a=%ld,%" PRIu64 " ", SELF, start) < 0) return 1;
        int written = failed ? printf("%s fail=%s,1\n", seq, failed) :
            printf("%s %s obs=%s,%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 "\n",
                   seq, argv[2], up, irq, v[0], v[1], v[2]);
        if (written < 0 || fflush(stdout) || ferror(stdout) || failed) return 1;
    }
    return rc == 0 ? 0 : 2;
}

#ifndef IRQ_EMBED
int main(int argc, char **argv)
{
    return guard_irq(argc - 1, argv + 1);
}
#endif
