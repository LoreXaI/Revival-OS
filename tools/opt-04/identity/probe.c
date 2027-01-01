/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Compile after including health.c with its main renamed. Only synthetic WWIDs
 * and the bbl reader for a synthetic missing path, never the sampler. */
#undef main
int main(int argc, char **argv)
{
    if (argc != 3)
        return 2;
    if (SAME(argv[1], "bbl"))
        return entry(argc, argv);
    for (int i=0; i<2; ++i) {
        FORMAT(disks[i].wwid,"%s",argv[i+1]);
        FORMAT(disks[i].seq,"%d",101+i);
    }
    for (int i=0; i<2; ++i) {
        fingerprint(&disks[i]);
        printf("%s %s\n",disks[i].key,disks[i].id);
    }
    return 0;
}
