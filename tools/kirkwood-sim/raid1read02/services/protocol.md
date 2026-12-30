# Scheda A/B · quanto costa selezionare il lettore?

Futura qualifica dedicata, in esclusiva a B con autorizzazione di A. Riprendere [custodia e ripristino READ-01](../../raid1read/evidence/protocol.md). Nessun lancio sul NAS da questo kit. Una replica per dose completa. I MiB ricevuti e le singole READ non sono repliche indipendenti.

## Previsioni da confutare

Confronto [calcolato](baseline.json) dalla [riduzione READ-01](https://github.com/LoreXaI/Revival-OS/blob/c48b8be3833044170469a6a97f72a5aece0d8b64/wiki/docs/testing/evidence/raid1-read-01/v1/results.json) nel guest ARM926. Primo e secondo ordine con strumenti differenti. BDI dei membri sempre 128 KiB.

| Politica | N256 su 264 MiB, letture membri | Arresto locale dopo 16 MiB, KiB oltre l'utile |
|---|---:|---:|
| REF MD128 | 2.179 / 2.189 | 129 / 134 |
| GLOBAL512 | 609 / 643 | 902 / 902 |
| GLOBAL1024 | 339 / 385 | 1.926 / 1.926 |
| Crescita a 512 dopo 16 MiB, ipotesi ideale a due regimi | 704 / 737 | come REF prima della crescita |
| Crescita a 1.024 dopo 16 MiB, stessa ipotesi | 451 / 494 | come REF prima della crescita |

Le ultime due righe stimano (16 × letture REF + 248 × letture globali) / 264. A transizione istantanea e costo uniforme si conserverebbe il 93,94% della riduzione propria di ogni globale. È una sensibilità a regime, non il primo ingresso effettivo in crescita né una stima del silicio. Una scansione saltata, una finestra già riempita o un'interruzione subito oltre soglia cambiano il risultato. Il caso breve usa 256 read da 64 KiB e include i metadati. Il limite locale del [piano](../PLAN.md) è 16 KiB oltre REF per il differenziale e il 75% della riduzione della migliore globale su entrambe le sequenze lunghe. Osservare sia un arresto esattamente alla soglia sia il primo rinnovo successivo.

## Come minimizzare le finestre?

1. Verificare inventario e guardie della 1.91, H3, LDMIA-U, p1, MD e slot sincronizzati sul 7042, nessuna manutenzione, standby, protezioni e servizi. Conservare limiti, scheduler e anticipo originali per ogni BDI. Usare soltanto un file ammesso, regolare, immutato e più lungo della RAM, circa 5 GB se disponibile. Fissare dimensione, digest, posizione, extents e zona. Per ogni dose riaprire dopo il cambio del parametro. Controllare la cache del solo file sia sul client sia sul NAS. Assenza di pagine con mincore autorizzato, senza invalidazioni globali. Conservare separatamente il controllo caldo. Evitare riattivazioni solo per il preflight.
2. **Primo confronto reversibile senza nuovo codice**. Controlli A/A MD128. Nello stesso ordine su identico file confrontare MD128 → 512 → 1.024 e sequenza inversa. Se la finestra è corta, mantenere la coppia 128 e 1.024 e inserire 512 se il costo di arresto o il ritardo del secondo servizio rendono dubbio 1.024. Salvare e rileggere il solo valore MD prima e dopo ogni dose, membri invariati. Separare lettura locale, arresto con drenaggio, e NFSv3 TCP a due worker e N256. Congelare prima dei confronti margini superiori allo scarto A/A e alla risoluzione dei due bordi. Se non diminuiscono le letture per MiB a pari settori nei due ordini, la previsione di aggregazione è smentita. Se migliorano solo le richieste, non promuovere.
3. **Controprova del consumatore**. Conservare NFSD ordinario, FSINFO, mount, rsize, READ effettive e geometria della pipe. A fase fissa aggiungere un secondo lettore breve su altro inode e controllo interattivo di listing. Solo se l'isolamento è dimostrabile, confrontare con un secondo lettore di altra regione sullo stesso inode, senza ampliare l'export. Una storia di 16 MiB già presente grazie al primo lettore non deve far crescere indefinitamente il secondo. Distinguere il riuso lato client dai contatori server. Misurare separatamente ritardo iniziale, p50/p95/p99/massimo delle consegne, progresso del secondo, memoria, CPU globale/MiB, settori, fusioni e richieste MD e dei singoli membri, IRQ 7042, byte richiesti, accettati e verificati. Controllare integrità fuori cronometro, precisando se si verifica la dose stessa o una replica. Drenare prima di attribuire l'eccesso. Mai sommare settori MD e HDD.
4. **Crescita selettiva** soltanto con intervento qualificabile separato dalla configurazione, a parità di lettore e controllo strumentale. Prima la stessa immagine con crescita esclusa, poi MD128 e crescita confrontata alla migliore nativa in entrambi gli ordini. Smentita pratica se al primo arresto si paga lo stesso eccesso delle globali, oppure se a pari integrità l'anticipo non restituisce CPU, banda o continuità oltre la variabilità, o penalizza gli altri servizi. RR escluso da questo confronto. Nessuna immagine sperimentale installabile per il solo esito del guest.
5. Fermare per errori, protezioni, indisponibilità, degrado, consumo anomalo o mancato progresso. Impedire avvii tardivi, chiudere i lettori posseduti, controllare identità, ripristinare il valore salvato e verificare aperture seguenti, servizi e volume anche dopo errore. L'originale va ripristinato anche se il client è scomparso. In caso di identità cambiata sospendere scritture e passare il recupero ad A/B. Una finestra non isolata resta descrittiva per i singoli indicatori validi.

## Il server ha davvero riaperto?

Se esposto, conservare nei bordi già previsti l'intero testo di /proc/fs/nfsd/filecache, disponibile anche senza NFSv4 (`fs/nfsd/nfsctl.c:1396`). Acquisirlo a servizio attivo, prima del cambio di limite e dopo la lettura, con quiescenza tra rilevamento iniziale e applicazione. Nessuna scrittura o svuotamento. Per l'analisi offline usare due estratti, grezzi o con prefisso CACHE, e il delta effettivo delle READ server riuscite.

```sh
python3 -B service_check.py --filecache prima.txt dopo.txt 1062
```

1062 è un esempio. In READ-02 le 14 finestre stream del guest nei due ordini mostrano 1.056–1.067 READ, cache vuota al primo bordo e un hit in meno delle acquisizioni per ogni finestra. Quadro compatibile con un'apertura riusata. Il secondo bordo prima di pair segue sync e rilascio delle cache del solo guest. Non dedurre la vita naturale dell'apertura dai rilasci.

La riga total inodes riflette la tabella, non tutti i riferimenti aperti. Il contatore hit precede la possibile rottura di lease, acquisitions conta successi, allocations può includere tentativi concorrenti. Lettura globale non atomica. Verificare assenza di errori, attività concorrente, riavvio e wrap. Mancanza del file, incongruenza o secondo utente impediscono l'attribuzione esclusiva, non invalidano automaticamente il trasferimento. Per conoscere davvero ra_pages e intervallo letto serve un riscontro dedicato nel guest.
