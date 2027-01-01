# RAID1-READ-03 · Quando conviene allungare la lettura anticipata?

**Portare GROW512 e ADAPTIVE sulla stessa immagine, con MD128 all’avvio.** A parità di servizio scegliere GROW512. ADAPTIVE ha interrotto l’anticipo sotto pressione e lo ha ripreso più spesso su NFS, ma nel confronto a due worker ha peggiorato il p99 in entrambi gli ordini. Conservare il riferimento nativo finché il Feroceon non conferma il beneficio.

Sviluppo sperimentale per 1.91 sul Kirkwood 88F6282, Linux 6.12.119 H3. Base Git `0e5b5064`, USB SMART-FINAL-01 combined-8 `464d73db` attestata da B, distinta dalla p1 storica del ramo. Metodo Revival 1.1 di main `cde24dfb`. [Indice](index.md) · [Confronti fisici storici](raid1-read-phy.md) · [LDMIA-U](raid1-191.md) · [SIM-09 e matrice aggiornata](https://github.com/LoreXaI/Revival-OS/blob/c28a82f38ed49ad455df9dd41fdeb941e0b7fe0e/wiki/docs/testing/raid1-read-03.md).

## Perché il conteggio si fermava a 202?

Nella [traccia storica](evidence/raid1-read-03/v1/bridge3.csv.gz) le 2.117 READ sono contigue all’ingresso, con 28 arretramenti nell’ordine dei ritorni. La concessione 202 avviene a pagina 292016. Il selettore attende il marcatore 292144. Vede prima 292176 dall’altro worker, poi 292144 e 292192. La forma della finestra non è più quella attesa. Il riconoscimento si azzera mentre il client continua a leggere in ordine. La cache NFSD ha una sola allocazione e 2.116 riusi.

La [ricostruzione](evidence/raid1-read-03/v1/rca117.json) segue anche le ripartenze per indice valido diverso da quello previsto, invisibili al solo contatore dei rifiuti. Dopo 117 MiB la più lunga delle 40 serie raggiunge 3.424 pagine di distanza. GROW512 ne richiede 4.096. Ventitré serie raggiungono 512, ma il primo anticipo diverso cambierebbe i marcatori successivi. La console storica non registra il tempo di ogni visita né identifica una specifica pagina espulsa.

### Quanto dipende dal laboratorio?

[Quattro controprove](evidence/raid1-read-03/v1/cache-public.json) con un solo worker NFSD, client NFSv3 TCP sulla stessa macchina ARM926 e richieste applicative da 128 KiB. Nel secondo passaggio il solo client rilascia ogni 8 MiB consumati con POSIX_FADV_DONTNEED. Ordine fisso, server riavviato fra le dosi. N256 fissa il massimo. Le 2.114–2.115 READ si avvicinano alle 2.113 misurate da A e B.

| RAM guest | Cache client | Prima crescita di pgscan, MiB | Primo deficit di grant, MiB | Grant finali |
|---|---|---:|---:|---:|
| 256 MiB | Ordinaria | 112–120 | 117–118 | 225 |
| 256 MiB | Rilascio | 216–224 | 224–240 | 426 |
| 160 MiB | Ordinaria | 64–72 | 64–80 | 200 |
| 160 MiB | Rilascio | 120–128 | 144–160 | 320 |

I bordi delimitano il primo scarto rispetto a due concessioni per MiB dopo 16 MiB. A 64 MiB le pagine file inattive aggiunte per pagina utile scendono da 2,008 a 1,008. Le due cache nello stesso guest spiegano la sensibilità alla RAM. Basta un worker per perdere la crescita. La scansione di memoria può precedere di più intervalli il primo deficit. Il limite di 117 MiB non è trasferibile al NAS con client remoto. Sul banco servono il progresso intermedio, la distanza tra grant e quella fra ultimo marcatore e fine dose.

## Che cosa cambia nel kernel?

Il [codice](https://github.com/LoreXaI/Revival-OS/tree/6a2a6033ad689614963ece247006e35aec393f4e/tools/raid1-read-03) modifica il solo mm/readahead.c. Nessun delta RX, TX, RAID1 o SCHED-01. Il kit unificato precedente avrebbe introdotto variabili Ethernet e una diversa composizione dei moduli. La prima [patch GROW](evidence/raid1-read-03/v1/0001-grow.patch.gz) si usa da sola. La seconda [patch ADAPTIVE](evidence/raid1-read-03/v1/0002-adaptive.patch.gz) si applica sopra la prima.

| Modo | Comportamento |
|---|---|
| 0 | REF nativo. Per le comparative globali disarmare e riaprire i file dopo ogni cambio di BDI. |
| 3 | GROW512 storico. Dopo 4.096 pagine di distanza tra marcatori attesi, passo 128 e coda nativa 32. |
| 1 | GROW1024 di controllo con passo 256, stessa soglia. |
| 4 | ADAPTIVE. Soglia iniziale 4.160 pagine, passo 64, poi 128 dopo altre 512 pagine. |

Una pagina vale 4 KiB. La crescita richiede MD128, file di almeno 32 MiB, ordine zero, richiesta fino a 32 pagine, forma individuale 32/32, posizione coerente e spazio per passo e coda prima di EOF. La dimensione individuale nativa non viene innalzata. Dopo un rifiuto vicino a una sequenza già qualificata, ADAPTIVE esige di nuovo 512 pagine consecutive prima del gradino da 256 KiB. Scarto superiore a 96 pagine, pausa oltre due secondi, altro lettore osservato, scrittore sul file, mapping scrivibile, degradazione, recupero MD o memoria insufficiente riportano alla soglia iniziale. Un altro lettore causa un’attesa di un secondo. Non ci sono timer periodici o allocazioni per marcatore.

La prima versione guardava solo la RAM libera. In long2 ha respinto 60 visite locali e 38 NFS e ha perso la ripresa. Quella finale richiede, sotto la riserva più 256 pagine, almeno 2.048 pagine file inattive al netto delle pagine sporche e in scrittura. È una stima economica, senza scansione delle zone. Un controllo temporaneo a 128, 256 o 512 KiB limita il modo 4. A 128 rimane attivo il percorso Linux. Sospendere anche quello nativo esporrebbe il lettore a ulteriori attese. La politica decide da sola mentre il custode mantiene l’autorizzazione.

**Perimetro.** Un solo inode ext4 su md0 e una descrizione aperta del lettore, fissata fino al disarmo. Un cambio osservato del BDI blocca la crescita fino al riarmo. I contatori sono per sessione e dopo il disarmo rimangono leggibili. La contesa su altri file, i lettori serviti interamente dalla cache e l’autotest interno SMART possono non essere visibili. Il futuro SCHED-01 potrà imporre un limite senza entrare nel percorso dei dati. Nessuna abilitazione automatica su tutto il volume. L’eventuale applicazione a disco singolo, RAID0/5/6/10 richiede una verifica per geometria, limiti nativi e stato del volume. La matrice del simulatore tratta chunk, stripe e livelli separatamente dalla selezione RAID1. RR-LBA e rivalutazione HDD restano fuori dal kit.

## Cosa ha dimostrato ARM926?

[Prove e contatori](evidence/raid1-read-03/v1/guest.json) con l’estratto cache separato. Diciassette avvii della configurazione finale per 68 casi e un pilota di quattro casi. QEMU senza rete esterna, RAID1 sintetico metadata 1.0 LDMIA-U, ext4, file sparso di 5 GiB popolato per 266 MiB dall’offset 1 GiB. La lunga usa 264 MiB freddi, verifica i dati durante la lettura, poi controlla smontaggio, riassemblaggio e filesystem. Linux guest e DTB VersatilePB sono distinti da quelli Kirkwood. L’esecuzione usa i programmi di combined-8 senza riprodurre tutto il carico dei servizi H3.

| Servizio e variante | Concessioni nei due ordini | Letture membri | p99 per 128 KiB, ms |
|---|---:|---:|---:|
| Locale GROW512 | 496 / 496 | 629 / 630 | 1,623 / 1,742 |
| Locale ADAPTIVE | 499 / 484 | 634 / 685 | 2,369 / 1,632 |
| NFS GROW512 | 292 / 194 | 1.266 / 1.596 | 5,157 / 5,257 |
| NFS ADAPTIVE | 497 / 232 | 868 / 1.562 | 6,430 / 5,525 |
| HTTP GROW512 | 473 / 462 | 704 / 734 | 4,822 / 5,162 |
| HTTP ADAPTIVE | 500 / 500 | 657 / 657 | 4,862 / 4,008 |

I grant precedono le allocazioni. I passi intermedi da 256 KiB contano singolarmente. La copertura nominale locale GROW512 è 248 MiB per ordine, ADAPTIVE 247,5 e 240 MiB. Le letture locali globali a 128, 256, 512 e 1.024 KiB producono rispettivamente 2.114, 1.062, 538 e 276 richieste. GROW1024 ne produce 458. Su NFS a due worker ADAPTIVE riparte 13 e 3 volte. Nel secondo ordine l’ultimo marcatore è a pagina 317926, a circa 46 MiB dal termine. La sola riattivazione non prova continuità. I tempi includono il verificatore. Le latenze HTTP misurano il completamento dei blocchi ricevuti e includono l’avvio nella prima osservazione. Il server è lighttpd 1.4.81 della p1, con richiesta Range su loopback.

A 16 MiB entrambe le finaliste lasciano 192 KiB extra. A 16 MiB + 192 KiB entrambe ne lasciano 128. Il modello ideale aveva anticipato la prima concessione. Aggiungendo tagli reali a +320, +448 e +640 KiB si osservano 512/384/192 KiB per GROW512 e 128/128/192 per ADAPTIVE. I settori supplementari includono eventuali metadati. Nel modello a regime la coda media sui 16 tagli equiponderati coincide a 352 KiB. La differenza iniziale da sola è insufficiente per scegliere.

Le letture locali da 64 KiB su 96 MiB attivano entrambi i modi. A 1 MiB per chiamata nessuna concessione. Il risultato limita l’aspettativa per grandi READ, senza stabilire il req_count interno di Samba. ReadyMedia e SMB cifrato rimangono geometrie simulate. Non sono state eseguite sessioni applicative di quei due servizi, prove fisiche o misure del MAC e degli IRQ 7042.

### Protezioni e controprove

- Con il check MD attivo nessuna concessione. A 190 e 220 MiB anonimi resta utilizzabile la cache. A 228 MiB la protezione interviene 388 volte, zero grant nei primi 72 MiB e 20 nei successivi 24 dopo il rilascio, senza OOM.
- Due processi con aperture distinte sullo stesso file e poi lettore e scrittore su intervalli disgiunti producono 161 visite dell’altro lettore e 314 veti per contesa. Riprese confermate. Cambio BDI 128 → 256 → 128 con conflitto persistente fino al disarmo.
- EIO su entrambi i membri sintetici con registrazioni MD per lo stesso blocco. Nessun grant per i successivi 24 MiB. Dopo il solo consiglio esplicito NORMAL, 19. Verificati anche RANDOM, SEQUENTIAL, salto, troncamento, fine file, disarmo, cambio tetto, comando invalido, EOF del custode e SIGKILL.
- La revisione indipendente ha anticipato il controllo dei lettori esclusi prima di trattenere una descrizione scrivibile. La discesa del tetto impedisce nuovi invii durante il drenaggio. Il controllo riguarda gli invii ammessi, senza cancellare operazioni già consegnate al dispositivo.
- Due tentativi esclusi dai conteggi. long1 si è fermato in compilazione per confronto signed/unsigned. long3 non ha raggiunto l’ammissione NFS dopo lo stop del server. La fixture attende il rientro e rinnova le aperture fra dosi. long2 conserva il difetto della prima politica di memoria e non contribuisce alla classifica.

## Come qualificare con un solo ingresso diagnostico?

[Build e moduli](evidence/raid1-read-03/v1/build.json) · [Controprove di confezionamento](evidence/raid1-read-03/v1/audit.json) · [Protocollo per A e B](https://github.com/LoreXaI/Revival-OS/blob/6a2a6033ad689614963ece247006e35aec393f4e/tools/raid1-read-03/HANDOFF.md).

Due alberi oggetto su sorgente comune producono gli stessi ELF e zImage. Il totale text/data/bss di readahead.o passa da 2.751 a 5.346 byte con GROW e 6.358 con ADAPTIVE. La uImage cresce di 1.464 byte. Margine nel prefisso 168.340 byte. Tutti i 50 moduli H3 coincidono. Due confezioni coincidono su sette file. Sessanta controlli negativi e 258 punti d’interruzione simulati per verso e riempimento. Manifesto diagnostico `865bcfd6`, andata `d4018eef`, ritorno H3 indipendente `ec53dde3`, p1 e RootFS1 identiche a destinazione. Il passaggio TFTP vendor riscrive anche RootFS1. Conservare il recupero delle due regioni. Il modello non certifica un writer fisico.

1. Precedenza SMART-FINAL-01. Solo dopo revisione di A e autorizzazione del turno a B, verificare boot, p1, stato del turno SMART, BBL, moduli, volume, file di prova e rientro. Nessun riuso dei vecchi gate Ethernet. Riferimento MD128 a controllo disarmato, A/A per stimare rumore e costo del diagnostico.
2. Locale fredda in ordini opposti con MD128, MD512 e le due finaliste a MD128. Obiettivo per ordine REF + 0,75 × (MD512 − REF). Sullo storico 93,30 e 96,57 MiB/s. La differenza A/A storica di 18,88 MiB/s rende necessario superare anche il rumore attuale. Se MD512 non offre margine ripetibile, fermare il confronto prestazionale. Verificare anche la coda a 16 MiB, +192 e +320 KiB.
3. NFS N256, poi secondo lettore solo sulle finaliste utili. Registrare le concessioni per tratto a 16, 96, 112, 116, 117, 118 e 264 MiB, ultimo indice e massima distanza. Conservare primo MiB, mediana, p95, p99, massimo, CPU per MiB, settori, fusioni, IRQ 7042 e attivazioni di rete. Una regressione di continuità ripetuta nei due ordini oltre il margine A/A esclude la promozione generale anche se scendono gli IRQ. Con MD512 globale lo storico NFS perse 9,69/5,64 MiB/s mentre calavano gli IRQ e salivano NET_RX e NET_TX. Misurare il fondo della nuova p1 separando dashboard e manutenzione. Nessuna correzione aritmetica con il vecchio idle.
4. Arresto immediato per integrità, protezioni, perdita della custodia o identità errata. Un bordo tardivo limita il solo indicatore interessato. A risultato equivalente preferire GROW512. Ripristinare REF, MD128 e H3, verificando servizi e persistenza del turno. Nessuna firma o installazione in questo mandato.

## Riproduzione

[Procedura e sorgenti](https://github.com/LoreXaI/Revival-OS/blob/6a2a6033ad689614963ece247006e35aec393f4e/tools/raid1-read-03/README.md) · [Manifesto](evidence/raid1-read-03/v1/manifest.json) · [Impronte](evidence/raid1-read-03/v1/SHA256SUMS.txt).

Dalla radice sperimentale eseguire `python3 -B tools/raid1-read-03/checks.py` e `python3 -B tools/raid1-read-03/test_rca117.py`. I grezzi privati sono in raid1-read-03/c e la console storica in diag-v3-final/c/one/bridge3. Le righe di stato sono ordinate secondo words. I campioni a modo zero vanno ignorati per l’attività della prova precedente. Al consolidamento A riconcilia la pagina e il simulatore con il laboratorio di main.
