# Prima integrazione · controlli antecedenti alle modifiche

[Impronte e licenze](inputs.json) fissate dal contenuto Git delle tre revisioni di riferimento. Le fonti appartengono a LoreXaI/Revival-OS. La licenza del repository è conservata alla radice. I file con intestazione SPDX conservano la propria indicazione. Le funzioni Linux vengono estratte solo in directory temporanee dalle sorgenti locali verificate.

- SATA 16f0401. Eseguito `python3 -B docs/evidence/v1.91-rc1/sata-mv/sim/verify.py --tree "$TREE_R4"` dalla radice. 27 prove superate e quattro allegati riprodotti byte per byte, comprese le 960 sequenze sull’ACK. [Esiti del singolo dispositivo](../../../../docs/evidence/v1.91-rc1/sata-mv/sim/README.md).
- Ethernet 3d40776. In un archivio Git isolato, Python 3 e Linux 6.12.119 r4. Eseguiti i controlli C0, C1, C2, C3 e guardia e il confronto con `compare-poll-work.py --tree "$TREE_R4"`. [Tabella originaria](poll.tsv) con le righe del modello e del banco C. I programmi C richiedono compilatore host, ASan, UBSan e GNU patch. LeakSanitizer escluso in questo ambiente.

Il confronto `mixed` immette 63 TX e 40 RX già assegnati. r4 impiega tre poll, C1 due e C2 uno. Gli esiti si riferiscono alle rispettive suite, senza costi di contesa CPU. Nessun dispositivo contattato.
