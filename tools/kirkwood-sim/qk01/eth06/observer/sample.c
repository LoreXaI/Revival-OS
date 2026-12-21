// SPDX-License-Identifier: GPL-3.0-or-later
/* Disposable QK guest fixture only. Never an authorization to run on H3. */
#define _POSIX_C_SOURCE 200809L
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <stdlib.h>

int main(int argc, char **argv)
{
    char cmd[16], path[64], record[256], line[32];
    int relay = argc == 2 && !strcmp(argv[1], "relay");
    if (argc != 2 || (!relay && strcmp(argv[1], "local"))) return 2;
    while (fgets(cmd, sizeof cmd, stdin)) {
        int health = !strcmp(cmd, "H\n");
        if (!strcmp(cmd, "Q\n")) return 0;
        if (!health && strcmp(cmd, "I\n")) return 2;
        size_t used = 0;
        for (int i = 0; i <= (health ? 11 : 0); ++i) {
            snprintf(path, sizeof path, "f%d", i);
            FILE *fp = fopen(path, "r");
            if (!fp || !fgets(line, sizeof line, fp) || fgetc(fp)!=EOF || ferror(fp)
                    || fclose(fp) || !strchr(line, '\n')) return 3;
            line[strcspn(line, "\n")] = 0;
            int n = snprintf(record+used, sizeof record-used, "%s,", line);
            if (n < 0 || (size_t)n >= sizeof record-used) return 3;
            used += (size_t)n;
        }
        if (health) {
            int found = 0;
            for (int i = 0; i < 16; ++i) {
                snprintf(path, sizeof path, "fd/%02d", i);
                ssize_t n = readlink(path, line, sizeof line);
                if (n < 0 || n >= (ssize_t)sizeof line) return 4;
                line[n] = 0;
                if (!strcmp(line, "socket:[1234]")) { found = 1; break; }
            }
            record[used++] = found ? '1' : '0';
            record[used] = 0;
        }
        const char *want = health ? "50,idle,idle,idle,idle,idle,idle,idle,idle,idle,idle,idle,1" : "50,";
        printf("OBS %s\n", relay ? record : !strcmp(record,want) ? "OK" : "FAIL");
        if (fflush(stdout)) return 5;
    }
    return 6;
}
