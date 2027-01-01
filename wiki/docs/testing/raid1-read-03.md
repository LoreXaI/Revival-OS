# RAID1-READ-03 · Quando conviene allungare la lettura anticipata?

**Esito [03C](#conviene-evitare-il-reclaim-diretto-nel-supplemento).** Conservare il kit 03B-C `1f98ffba`. Il supplemento opportunistico evita il reclaim diretto delle sue allocazioni, ma aumenta le letture ai membri e il beneficio di latenza rimane incerto.

**Aggiornamento [03B](#come-recuperare-la-crescita-senza-replicare-il-selettore).** Per una sola transizione proporre READ-03B-C con COMPACT e GROW512. Mantenere MD128 ordinaria. Il p99 NFS richiede una verifica specifica.

**Prima selezione 03, conservata per confronto.** Portare GROW512 e ADAPTIVE sulla stessa immagine, con MD128 all’avvio. A parità di servizio scegliere GROW512. ADAPTIVE ha interrotto l’anticipo sotto pressione e lo ha ripreso più spesso su NFS, ma nel confronto a due worker ha peggiorato il p99 in entrambi gli ordini. Conservare il riferimento nativo finché il Feroceon non conferma il beneficio.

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

## Come recuperare la crescita senza replicare il selettore?

**READ-03B semplifica la ripresa dopo una discontinuità.** COMPACT sottrae un passo di credito per un piccolo scostamento e lascia a Linux il recupero del marcatore. Un salto ampio azzera il credito. Si evita così sia di certificare una lettura mai osservata sia di ripartire sempre da zero. La soglia è espressa in pagine equivalenti, senza timer. Questo migliora la continuità dell'anticipo nel guest. La latenza applicativa resta la discriminante per la 1.91.

Sorgenti [45807250](https://github.com/LoreXaI/Revival-OS/tree/45807250b1bc8618d27bafc7d0cf2f9b151b57a9/tools/raid1-read-03b), base 03 invariata `865bcfd6`, stessa p1 combined-8. Il [simulatore](https://github.com/LoreXaI/Revival-OS/blob/9631e2c27a49d1c1ab11ed4c15f1ef25c1a11441/wiki/docs/testing/raid1-read-03b.md) conserva separati previsione, prove fisiche storiche e convalida su tracce note. La [raccolta ARM926](evidence/raid1-read-03/native-v1/guest.json) contiene 139 casi in 29 avvii di sette kernel, inclusi i prototipi intermedi. Due [prove fallite](evidence/raid1-read-03/native-v1/failures.json) sono conservate a parte. Solo cinque avvii appartengono al gruppo finale compact. Le 18 dosi della serie qualify condividono un avvio. Il tempo del guest include la verifica dei contenuti.

### Quali idee hanno resistito alle controprove?

- **Riordino.** Sullo storico bridge3, un solo intervallo futuro porta da 351 a 1.960 i ritorni NFSD riconosciuti su 2.117. Il primo 292144 è l'attesa, le tre visite successive sono 292176, 292144, 292192. Rimane invisibile l'intervallo di pagine da 292160 a 292175. Il riordino applicato alle sole visite produce zero eventi eleggibili. Accreditare il salto alla cieca accetta anche una lettura sintetica a buchi. Conservare il principio di OpenZFS per i percorsi che vedono la domanda completa. [Replay](evidence/raid1-read-03/native-v1/precedents.json) e [fonti OpenZFS, JuiceFS, FreeBSD, Ceph e Linux](https://github.com/LoreXaI/Revival-OS/blob/45807250b1bc8618d27bafc7d0cf2f9b151b57a9/tools/raid1-read-03b/PRECEDENTS.md).
- **Limite nativo.** NATIVE512 delega la crescita a Linux. La finestra interamente asincrona anticipa troppo il rinnovo. A 17 MiB il guest legge 704 KiB in eccesso contro 192 di BOUNDED e REF, confermando il differenziale previsto di 512 KiB. A 16 MiB + 192 KiB tutti e tre leggono 128 KiB extra. Il totale dei settori può includere metadati. Conservare solo 32 pagine asincrone riduce l'esposizione. Il solo abbassamento del tetto non assicura la contrazione della finestra già cresciuta.
- **Credito e anticipo separati.** NEAR tollera piccoli arretramenti. COMPACT usa un unico credito saturante per descrizione aperta e conserva la forma nativa 32/32 nel percorso del marcatore. Dopo 130 rinnovi da 32 pagine concede 64 pagine, poi 128, conservando una coda asincrona di 32. Le visite inattese e gli scostamenti vicini sfavorevoli consumano fino a 32 crediti. Oltre 64 pagine di distanza da prev_pos riparte da freddo. La distanza è un indizio, non una misura dei byte effettivamente consumati. Le richieste esplicite restano native.
- **Memoria.** Prima della crescita si verifica se le pagine libere scendono sotto le riserve più 256 pagine e contemporaneamente le pagine file inattive scendono sotto RAM/32 più dirty e writeback. È una stima prudenziale della cache disponibile. Nessuna scansione di zone, allocazione per flusso o lettura aggregata di tutti i contatori a ogni visita. La telemetria ai bordi distingue reclaim diretto, kswapd, refault, dirty e attese. [Disassemblati e costo dei prototipi](https://github.com/LoreXaI/Revival-OS/blob/45807250b1bc8618d27bafc7d0cf2f9b151b57a9/tools/raid1-read-03b/VM.md). Il conteggio di istruzioni di rr_decide riguarda i modi 5–7.
- **Apprendimento.** Separando gli avvii da 160 e 256 MiB, l'albero distillato sceglie una sola soglia di 4.096 pagine libere. Prevede il calo sotto 32 concessioni nei successivi 16 MiB con 0/28 e 1/28 errori, gli stessi della regola manuale. La soglia predice un comportamento della vecchia politica su quattro dosi. Non dimostra quando convenga contrarre. Nessuna dipendenza ML nel kernel.

### Che cosa succede oltre la RAM?

La prova wide/hot legge 544 MiB dopo avere scaldato un altro file da 8 MiB. Le 2.048 pagine di quest'ultimo restano residenti ai dieci bordi in tutte e sette le dosi. Il totale extra comprende il riscaldamento. GROW512 e ADAPTIVE mostrano distanze massime fra concessioni di 10.783 e 4.219 pagine. NATIVE512, BOUNDED e NEAR scendono rispettivamente a 156, 160 e 155. Questa prova non include COMPACT e non prova l'assenza di espulsioni fra bordi.

Su NFS con un worker, 256 MiB e client nello stesso guest, NATIVE512 e BOUNDED concedono 371 e 265 volte. A 160 MiB si osservano 304 e 252 concessioni. Rilasciando la cache client ogni 8 MiB a 256 MiB si arriva a 497 per entrambi. Il rilascio modifica anche la temporizzazione. Resta distinto da un client esterno. Con 512 MiB nominali e 64 riservati ad altro, il modello richiede almeno 80 MiB di ricambio per due copie di 264 MiB. Il server separato può contenerne una. Non si presume che scompaiano le inversioni. Il flag NOREUSE non impedisce da solo la marcatura dei folio acceduti nelle letture buffered e splice di Linux 6.12.119. Nessuna espulsione forzata in produzione.

### Quanto lavoro rimane nella serie finale?

Lettura locale con richieste da 128 KiB su RAID1 sintetico ext4. Ogni coppia REF indica il prima e il dopo. Banda del guest in MiB/s, valori dei membri sommati.

| Dose | REF MD128 | MD512 globale | GROW512 | COMPACT |
|---|---:|---:|---:|---:|
| 264 MiB, letture | 2114 / 2113 | 533 | 633 | 639 |
| 264 MiB, banda | 118,02 / 119,27 | 138,98 | 136,02 | 138,99 |
| 544 MiB, letture | 4359 / 4363 | 1105 | 1593 | 1208 |
| 544 MiB, banda | 112,24 / 115,29 | 132,97 | 130,24 | 130,61 |
| 544 MiB, massimo per richiesta in ms | 7,87 / 7,95 | 7,77 | 7,93 | 16,70 |

A 544 MiB COMPACT concede 1.057 volte, con distanza massima di 128 pagine. GROW512 concede 929 volte, con un massimo di 4.253 pagine. La differenza di banda fra le due è di appena 0,37 MiB/s. A 16 MiB COMPACT non concede alcuna crescita. L'eccesso osservato è 204 KiB. Nel pilota compact0 a 16 MiB + 192 KiB era 140 KiB. Ripetere i due tagli a parità di contesto prima della selezione fisica.

NFS N256, due worker, 264 MiB, 2.112 letture applicative per dose. Si contano da 2.118 a 2.127 READ del client. Il massimo tra due concessioni può occultare una lunga coda priva di crescita. La posizione finale è relativa al primo GiB, con risoluzione di una pagina.

| Modo in ordine | Ultima a MiB | Concessioni | Letture membri | MiB/s guest | p99 ms | Max ms | allocstall_normal |
|---|---:|---:|---:|---:|---:|---:|---:|
| REF | — | — | 2181 | 46,50 | 6,257 | 13,325 | 360 |
| GROW512 | 113,69 | 196 | 1602 | 48,01 | 6,527 | 11,654 | 284 |
| COMPACT | 264,11 | 494 | 867 | 49,58 | 6,305 | 9,305 | 431 |
| REF | — | — | 2191 | 46,06 | 6,080 | 9,481 | 315 |
| COMPACT | 264,07 | 492 | 876 | 49,03 | 6,484 | 11,062 | 382 |
| GROW512 | 163,08 | 204 | 1579 | 47,62 | 5,948 | 8,971 | 323 |
| REF | — | — | 2195 | 46,36 | 6,012 | 9,614 | 289 |

Il client può anticipare oltre l'ultimo byte utile. Su COMPACT il p99 supera il maggiore dei tre REF di 48 e 227 µs. I conteggi di pagine scansionate dal reclaim diretto sono 22.962 e 21.289 contro 16.699–20.158 su REF. I refault file aumentano di 22 in tutte le dosi. NET_RX aumenta di 7.969 e 7.956 contro 8.175–8.278, senza ritrasmissioni. La coincidenza di più attese e p99 maggiore suggerisce di misurare la pressione con il client esterno. I totali non localizzano le pause e non attestano un effetto sul MAC Marvell. Il primo lotto compact0 aveva p99 peggiore in un ordine e migliore nell'altro.

### Quali garanzie e quali limiti rimangono?

Il nuovo campo occupa quattro byte liberi nella struttura ARM EABI da 32 byte. La variante automatica ammette file regolari ext4 su RAID1 MD, senza vincolo al nome md0, con pagine da 4 KiB, limiti individuale e del volume pari a 32 pagine e richieste fino a 32. Mantiene i percorsi ordinari per EIO, scrittura sullo stesso inode, mapping scrivibile, degradazione, recupero MD, consigli incompatibili ed EOF vicino. La diagnostica limita la prova a un inode ma non sceglie un lettore esclusivo nei nuovi modi. I worker che condividono una descrizione condividono anche il credito indicativo. Nessuna rilevazione autonoma del test SMART interno, nessuna politica per altri livelli, nessuna modifica a LDMIA-U, FailFast o al selettore. RR-LBA e rivalutazione HDD restano congelate.

Il primo NEAR manteneva credito attraverso un salto seguito da accessi isolati. Dopo la correzione, gli ingressi sincroni invalidano o riducono il credito anche nel ramo forzato. Su COMPACT le concessioni restano a 12 attraverso RANDOM e i successivi 9 MiB normali, riprendono fino a 26, restano a 26 attraverso i buchi e i primi 10 MiB contigui, quindi riprendono. Superate le controprove con scrittore, due lettori, troncamento, consigli, cambio del limite, check MD, EIO e 228 MiB anonimi. Durante la pressione zero concessioni fino a 72 MiB e 29 dopo il rilascio a 96 MiB. La prova automatica su due file e riaperture aveva campionato solo la fase minima. Quattro bordi mincore mostrano 32, 128, 96, 64 pagine davanti a entrambi i lettori. La suite completa del diagnostico non è stata replicata sulla variante senza controllore.

[Complessità](evidence/raid1-read-03/native-v1/complexity.json) e [oggetti Kirkwood](evidence/raid1-read-03/native-v1/objects.json) distinguono codice permanente e osservazione. Da 108 a 52 righe sostanziali rispetto ad ADAPTIVE, da 22 a 8 diramazioni esplicite e da 52 a 35 decisioni includendo gli operatori logici. Il dimezzamento riguarda righe e diramazioni. L'oggetto automatico aggiunge 688 byte di testo a 2.612, con dati invariati. Il diagnostico C occupa 6.596 byte di testo nello stesso oggetto. Nessuna stima di cicli a partire dai byte.

### Quale kit proporre ad A e B?

Una transizione con READ-03B-C `1f98ffba`, avvio REF, confronti 3 e 8 sulla stessa immagine. Conservare 4 per un dubbio residuo. Il kit largo `05afbd41` resta offline. [Identità e prove del ritorno](evidence/raid1-read-03/native-v1/kits.json) e [procedura per A e B](https://github.com/LoreXaI/Revival-OS/blob/45807250b1bc8618d27bafc7d0cf2f9b151b57a9/tools/raid1-read-03b/HANDOFF-B.md). Due alberi oggetto per kit, 50 moduli verificati, sette file riprodotti, 60 controlli negativi per coppia e quattro sequenze simboliche di 258 interruzioni per kit. La p1 resta invariata. Il transito vendor coinvolge anche RootFS1. È richiesta una verifica indipendente prima di qualsiasi uso. Rientro H3 `ec53dde3` su USB `464d73db`.

**Criterio per il banco.** Conservare MD128 fino alla verifica di almeno il 75% del margine locale realmente separabile da MD512 e della continuità dei servizi. Rifiutare l'estensione generale se il peggioramento del p99 si ripete oltre la dispersione A/A. Nel caso di equivalenza favorire il minor costo permanente a parità di protezioni. Nessuna banda ARM926 è una previsione per il Feroceon.

Dalla radice del ramo eseguire `python3 -B tools/raid1-read-03b/checks.py`. [Ricetta](https://github.com/LoreXaI/Revival-OS/blob/45807250b1bc8618d27bafc7d0cf2f9b151b57a9/tools/raid1-read-03b/README.md) · [Manifesto](evidence/raid1-read-03/native-v1/manifest.json) · [Impronte](evidence/raid1-read-03/native-v1/SHA256SUMS.txt). Patch autonome su H3 da applicare singolarmente dopo decompressione. [COMPACT](evidence/raid1-read-03/native-v1/compact.patch.gz) · [Diagnostica C](evidence/raid1-read-03/native-v1/trial.patch.gz) · [NATIVE512](evidence/raid1-read-03/native-v1/native.patch.gz) · [BOUNDED](evidence/raid1-read-03/native-v1/bounded.patch.gz) · [NEAR](evidence/raid1-read-03/native-v1/near.patch.gz) · [Diagnostica larga](evidence/raid1-read-03/native-v1/diag.patch.gz). Grezzi privati in raid1-read-03/c-b. A curerà l'eventuale trasferimento delle conoscenze consolidate a main.

## Conviene evitare il reclaim diretto nel supplemento?

**Conservare COMPACT e il kit 03B-C.** Nel guest la variante 9 è la migliore delle due alternative. Il p99 migliora rispetto alla media dei riferimenti adiacenti in quattro confronti su quattro. Solo una volta il guadagno supera la differenza tra quei riferimenti. In tutte le coppie aumentano le richieste di lettura sui dischi. La rimozione della protezione sulla cache, modo 10, non offre un vantaggio stabile.

Esperimento separato su `experimental/raid1-read-03`, base `b1230b60`, [sorgenti e protocollo](https://github.com/LoreXaI/Revival-OS/tree/b0c2c440a2fd998a4cce2ed2e239072a153f2d92/tools/raid1-read-03c), Metodo 1.1 di main `64feeda2`. P1 combined-8 `464d73db`, Linux 6.12.119 H3. Il guest COMPACT di partenza ha riprodotto il kernel `e0160017`. Il kernel strumentato `d436ba12` serve solo alla verifica ARM926. Sette avvii, 36 casi, contenuti verificati. Il confronto con 03B riguarda il comportamento. I tempi si confrontano solo fra le nuove dosi con sonde equivalenti.

### Confine fra domanda e anticipo

In [filemap_get_pages](https://github.com/gregkh/linux/blob/v6.12.119/mm/filemap.c#L2520-L2608), con I indice della pagina marcata, la richiesta passata al percorso asincrono vale last_index meno I. Il limite di 32 pagine di COMPACT garantisce che la chiamata corrente finisca entro I+32 esclusa. Una READ concorrente o un tratto successivo della medesima RPC possono già volere altre pagine.

- Conservare il percorso sincrono, compreso il recupero con filemap_create_folio. A marcatore atteso, il nuovo lotto inizia da I+32. Le prime 32 posizioni restano native anche se alcune pagine sono residenti.
- A partire da I+64 rimuovere soltanto `__GFP_DIRECT_RECLAIM` dalla [maschera di readahead](https://github.com/gregkh/linux/blob/v6.12.119/include/linux/pagemap.h#L680-L683) del lotto COMPACT. Conservare NORETRY, NOWARN e il comportamento di kswapd. Stessa maschera per folio e inserimento, inclusi i tentativi XArray attraverso [filemap_add_folio](https://github.com/gregkh/linux/blob/v6.12.119/mm/filemap.c#L839-L980). Nessun cambiamento alle allocazioni di ext4 e BIO. L'operazione completa può ancora attendere.
- Il [ciclo Linux](https://github.com/gregkh/linux/blob/v6.12.119/mm/readahead.c#L205-L320) invia le pagine già preparate quando manca memoria. Se si perde il marcatore lasciamo intervenire il miss ordinario. Se è stato inserito prima dell'interruzione rimane disponibile. Nessun recupero a posteriori su pagine altrui. Nessuna nuova soglia di memoria o contabilità permanente.

### Risultati NFS N256

Due avvii con due worker e cache client e server nei medesimi 256 MiB. Letture da 264 MiB, 2.112 richieste applicative di 128 KiB per dose. Primo ordine 8–9–10–8–10–9–8, secondo 8–10–9–8–9–10–8. Le colonne riportano medie descrittive per dose, anche per il p99. La stima del beneficio usa invece le differenze rispetto alla media dei due 8 che racchiudono ciascuna coppia. I riferimenti centrali sono condivisi.

| Indicatore | 8 COMPACT | 9 Opportunistico con guardia | 10 Solo allocatore |
|---|---:|---:|---:|
| Dosi | 6 | 4 | 4 |
| p99 per richiesta, ms | 6,334 | 5,959 | 6,264 |
| Massimo per dose, ms | 11,460 | 8,831 | 9,338 |
| Banda guest, MiB/s | 50,43 | 50,31 | 50,41 |
| CPU occupata, tick/MiB a 100 Hz | 2,022 | 2,026 | 2,024 |
| Letture sui membri | 790,8 | 873,3 | 891,8 |
| Finestre parziali | 31,3 | 50,3 | 53,5 |
| Pagine supplementari inserite | 43.355 | 41.293 | 40.833 |
| Di cui usate almeno una volta sul server | 43.273 | 41.200 | 40.752 |
| Ingressi diretti nel supplemento | 44,83 | 0 | 0 |
| Pagine scansionate in reclaim diretto | 20.070 | 18.575 | 21.539 |
| Pagine scansionate da kswapd | 58.199 | 59.551 | 56.249 |
| allocstall normal + movable | 469,8 | 432,8 | 504,0 |
| Refault di file | 21,5 | 21,5 | 21,5 |

Complessivamente 269 ingressi in try_to_free_pages sul cammino di allocazione del supplemento in 8 e zero nei modi 9 e 10. Nessun ingresso osservato durante l'inserimento supplementare anche nel riferimento. I contatori di scansione e allocstall includono il resto del guest. I conteggi per task sono attribuzioni distinte, da non sommare ai totali. Le pagine usate sono quelle aggiunte con successo per cui è stato poi copiato o passato alla pipe almeno un byte prima dell'ultimo bordo. Il client può anticipare oltre l'utile. A 17 MiB locali tutte le varianti hanno usato 48 delle 128 pagine aggiuntive inserite, con 320 KiB extra. La rinuncia è efficace sotto pressione, non prevede la fine di una lettura breve.

| Coppia | Δ p99 modo 9, µs | Dispersione fra gli 8, µs | Δ letture membri | Δ pagine reclaim diretto | Δ allocstall |
|---|---:|---:|---:|---:|---:|
| Primo avvio, prima | −513,5 | 973 | +25 | −4.466 | −107 |
| Primo avvio, seconda | −196,5 | 751 | +66 | −2.371,5 | −57 |
| Secondo avvio, prima | −733,5 | 211 | +53,5 | −3.885 | −92,5 |
| Secondo avvio, seconda | −133 | 436 | +158,5 | +4.475,5 | +100,5 |

L'ultima concessione supera 263 MiB in tutte le dosi NFS. Parte delle attese si sposta verso la porzione nativa. Nel modo 10 si osservano anche 25 ingressi sul percorso di recupero della domanda nelle quattro dosi. Dai totali non si deduce la causa della singola pausa. Il loopback rende costoso il ricambio delle due cache e non misura i riposizionamenti degli HDD reali.

### Pressione, finestre interrotte e ritorno

In locale su 544 MiB, in ordine 8–9–10–8, le letture sono 1.204, 1.347, 1.373, 1.212. Il p99 è 3,265, 3,001, 3,008, 3,271 ms. La riduzione delle attese locali va pesata contro il maggiore lavoro storage. Con 228 MiB anonimi, nei primi 72 MiB le concessioni sono rispettivamente 4, 3 e 113 nei modi 8, 9 e 10. Dopo il rilascio riprendono in tutti i casi. La guardia limita la crescita senza assicurare uno zero assoluto. Superati check MD, riduzione su EIO e ripresa dopo NORMAL per tutti e tre i modi.

Interruzione singola agli indici relativi 32 e 80 prima del marcatore, 100 dopo il marcatore e ritorno sintetico di ENOMEM a 64 al posto dell'inserimento. Per ogni prova una finestra parziale e 55 complete entro 44 MiB. Il caso 14 esercita la gestione dell'errore nel chiamante, senza provocare un guasto interno di XArray. Il primo riscaldamento sparso ha ritardato la crescita senza centrare il marcatore. La controprova mirata ha incontrato due pagine residenti, una proprio sul marcatore. La crescita ha ripreso con dati integri.

### Trasferibilità a RX-PAGE

**Solo prima della cessione.** Sul miss tmpfs del [modo 23](https://github.com/LoreXaI/Revival-OS/blob/9631e2c27a49d1c1ab11ed4c15f1ef25c1a11441/tools/kirkwood-sim/asym01/convergence/nfs/RX-MISS.patch#L229-L242) l'eventuale ricambio opportunistico va tentato dopo la verifica dello slot e prima di trasferire proprietà e riferimenti. In caso di rinuncia conservare lo slot, il vettore RPC e la copia nativa. Dopo la cessione il [reintegro SUNRPC](https://github.com/gregkh/linux/blob/v6.12.119/net/sunrpc/svc_xprt.c#L658-L701) deve continuare a garantire avanzamento o arresto controllato. La [riserva ext4](https://github.com/LoreXaI/Revival-OS/blob/9631e2c27a49d1c1ab11ed4c15f1ef25c1a11441/tools/kirkwood-sim/asym01/convergence/nfs/RX-EXT4.patch#L171) serve al recupero dagli errori. Nessun riuso per il normale ricambio. Prima di introdurre un'altra allocazione per pagina, misurare gli stalli attribuibili a svc_alloc_arg. Verifica statica, nessuna modifica o nuova prova RX.

### Materiale per la revisione

[Console ridotte e impronte](evidence/raid1-read-03/opportunity-v1/guest.json) · [Dosi](evidence/raid1-read-03/opportunity-v1/doses.tsv) · [Confronti](evidence/raid1-read-03/opportunity-v1/contrast.json) · [Oggetti ARM](evidence/raid1-read-03/opportunity-v1/objects.json) · [Patch modo 9](evidence/raid1-read-03/opportunity-v1/guarded.patch.gz) · [Patch modo 10](evidence/raid1-read-03/opportunity-v1/allocator.patch.gz) · [Manifesto](evidence/raid1-read-03/opportunity-v1/manifest.json) · [Impronte](evidence/raid1-read-03/opportunity-v1/SHA256SUMS.txt).

Replay pubblico con `python3 -B tools/raid1-read-03c/checks.py`. [Ricetta privata](https://github.com/LoreXaI/Revival-OS/blob/b0c2c440a2fd998a4cce2ed2e239072a153f2d92/tools/raid1-read-03c/README.md), grezzi sotto raid1-read-03/c-c. Le due patch autonome si applicano singolarmente alla H3 originale. Riprodotti gli oggetti Kirkwood da entrambi gli alberi 03B, con testo 3.300, 3.376 e 3.292 byte per COMPACT, 9 e 10. Nessun nuovo firmware. Rivalutare 9 soltanto se il client esterno conferma il problema di latenza con pressione sul server. Custodia, disarmo e rientro restano quelli del kit 03B-C, previa revisione di A e B. Nessuna modifica alla candidata.
