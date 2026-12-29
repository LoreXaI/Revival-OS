# Quale confronto delle pagine conviene a RAID1?

**RAID1-OPT-01 · TS-419P+ · Linux 6.12.119 · candidata sperimentale 96.** Entrambe le varianti sono costruibili come singolo modulo. Il NAS è rientrato sulla 96 originale. Nessuna promozione. La 96 ha completato il GET simultaneo con integrità verificata e rientro separato. Nel check isolato REF raggiunge 35,98 MiB/s, C4 70,24 e LDMIA 78,04. La comparazione fra servizi e la replica in ordine inverso restano aperte. Nessuna modifica alla candidata, al regolatore MD o alla stabile.

[Prove di partenza sulla 96](p4.md) · [Metodo 1.1 e priorità](https://github.com/LoreXaI/Revival-OS/blob/9b23c44/wiki/docs/testing/opportunita.md) · [Protocollo congelato](https://github.com/LoreXaI/Revival-OS/blob/05935c9/tools/raid1-opt-01/PLAN.md) · [Sorgenti e riproduzione](https://github.com/LoreXaI/Revival-OS/tree/30f71ab/tools/raid1-opt-01)

## Che cosa cambia nel percorso attivo?

In Linux 6.12.119 il ciclo di [process_checks](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid1.c#L2300-L2335) confronta la copia leggibile di riferimento con ciascuna altra copia leggibile. Una sola differenza basta per contabilizzare i settori dell’intera richiesta. Il risultato lessicografico è superfluo. A due membri sani sono normalmente 256 confronti per MiB logico, su 2 MiB di dati letti. Sono operazioni logiche, diverse dal traffico fisico delle cache.

Le patch sostituiscono un solo predicato. Si entra nel ciclo veloce esclusivamente nel check esplicito, dopo una lettura riuscita, con pagina intera e indirizzi allineati a parola. La lunghezza parziale, il disallineamento e il repair conservano il confronto a byte. Anche il ramo di errore di lettura resta quello originale. Restano invariati barriere, profondità, buffer, BIO, SATA, CESA, priorità e servizi. RAID10 potrà riusare l’idea solo dopo verifiche proprie.

| Versione | Percorso verificato nel modulo H3 | Byte installabili | SHA-256 modulo | SHA-256 p1 |
| --- | --- | ---: | --- | --- |
| REF | Chiamata a memcmp a +57e8 | 40.124 | `017fd7f2` | `b4a5403a` |
| [C4](https://github.com/LoreXaI/Revival-OS/blob/05935c9/tools/raid1-opt-01/C4.patch) | Otto letture di parola e quattro XOR, riduzione con OR | 40.348 | `ec36bd65` | `65e2d0f0` |
| [LDMIA](https://github.com/LoreXaI/Revival-OS/blob/05935c9/tools/raid1-opt-01/LDMIA.patch) | Due letture multiple e quattro confronti per 16 B per lato | 40.284 | `f0c88ebc` | `fa8d7e51` |
| [BITMAP](https://github.com/LoreXaI/Revival-OS/blob/05935c9/tools/raid1-opt-01/BITMAP.patch) | Chiamata diretta a `__bitmap_equal`, con 32.768 bit | 40.292 | `b4f0c79f` | Solo controllo |
| [DIAG-REF](https://github.com/LoreXaI/Revival-OS/tree/30f71ab/tools/raid1-opt-01/diag) | Misura RC01 separata intorno al ciclo originale | 43.684 | `3e6d3c09` | `9c8dbab1` |

La prima revisione C4 convertiva i puntatori prima di verificare l’allineamento. È stata esclusa prima delle prove comparative. La versione provata `e3ad15f8` differisce la conversione e usa la disciplina di aliasing del kernel. LDMIA è circoscritta ad ARM in stato ARM con CPU_32v5. Il resto non nullo segnala anche una differenza nell’ultimo gruppo. Il compilatore preserva i registri richiesti. Negli altri profili si torna a memcmp. Con il wrapper bitmap_equal era possibile ottenere di nuovo memcmp.

## Come si distinguono quattro livelli di prova?

1. **Build.** Il replay degli oggetti della 96 e la ricostruzione pulita da archivio riproducono il riferimento fino all’ELF installabile. H3 `e6f1dd08`, GCC 13.3.0, zImage `a94678e0`, Module.symvers `daf240c8`. I quattro moduli coincidono fra replay e Kbuild. Per il solo obiettivo raid1.ko la prima prova di modpost segnalava simboli di md-mod irrisolti. La ricetta usa la selezione storica completa. C4 e LDMIA importano gli stessi 92 simboli del riferimento, 69 da vmlinux e 23 da md-mod. BITMAP aggiunge un export già presente nel kernel.
2. **Decisioni.** [MEM-04C](https://github.com/LoreXaI/Revival-OS/blob/295f13f/wiki/docs/testing/mem04c-pagine.md) partiva da 690 decisioni ARM e 552 host, 138 per metodo. Il nuovo test estrae il codice delle patch. Per ciascuna delle 11 esecuzioni verifica 159.753 confronti e 1.790 decisioni, di cui 895 repair. Copre da 1 a 128 settori, ogni byte, differenze multiple, sentinelle, errori, pagine protette e lunghezze parziali. Quattro esecuzioni host con sanitizzatori, quattro ARM926 e tre sui corpi macchina estratti dai moduli H3, ricollegando le chiamate. Su host LDMIA esercita il ripiego. In ARM sono verificati anche r4–r11. Nessuna divergenza. Sei controlli negativi rifiutano modifiche delle istruzioni o della destinazione.
3. **Avvio e integrità in guest.** Le immagini ARM926 esercitano MD su volumi sintetici. Il kernel VersatilePB e il controller SCSI emulato differiscono dall’H3 e dal Marvell del NAS. Il caricamento dei moduli del guest e la verifica dei predicati H3 rispondono a domande distinte.
4. **Servizio sul Kirkwood.** Le [misure RAM1](https://github.com/LoreXaI/Revival-OS/blob/295f13f/wiki/docs/testing/mem04c-ram1.md) riguardano il confronto isolato. Il risparmio di sistema richiede una nuova misura a dose controllata. I tempi TCG non entrano nella previsione fisica.

## Quanto si trasferisce dal microbenchmark?

Le mediane aggregate per numero di pagine sono calcolate di nuovo sulle 160 righe RAM1, raggruppando le distanze solo all’interno della medesima dimensione. Ogni campione confronta 4 MiB. Il rapporto nell’ultima colonna è (REF − C4) / (REF − LDMIA). Il [dossier originale](https://github.com/LoreXaI/Revival-OS/blob/295f13f/wiki/docs/testing/mem04c-ram1.md) mantiene separate le distanze e le coppie.

| Pagine per lato | REF ms CPU/MiB | Bitmap | C4 | LDMIA | Quota del risparmio LDMIA ottenuta da C4 |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 10,565 | 2,160 | 1,166 | 0,629 | 94,60% |
| 16 | 11,557 | 3,134 | 2,136 | 1,637 | 94,97% |
| 256 | 14,620 | 6,189 | 5,163 | 4,566 | 94,06% |

La 96 ha sostenuto un check isolato per 47,87 s a 35,976 MiB/s con CPU occupata al 100%, iowait nullo e costo globale di 27,79 ms/MiB. Le due metà **della finestra** danno 36,994 e 34,958 MiB/s. La posizione sul disco resta una variabile da controllare. I 29.006 completamenti di lettura e i 28.998 IRQ storage non identificano i lotti EDMA, né il costo fisso di ogni notifica. Il successivo limite potrebbe dipendere dalle code, dai dischi, dal bus o dai completamenti.

Se il confronto pesa una quota f del costo totale e il suo risparmio relativo è g, a parità di tutto il resto il risparmio globale è f × g. A 16 pagine, ipotizzando f = 20%, si avrebbe il 16,30% con C4 e il 17,17% circa con LDMIA. Per un vantaggio incrementale di due punti di CPU sul costo REF, il confronto dovrebbe pesare circa il 46,3%. Il dato dipende dal trasferimento dei rapporti locali. La memoria appena riempita da DMA può comportarsi diversamente. Sottrarre direttamente 11,557 dai 27,79 ms/MiB mescolerebbe prove diverse.

## Come si passa da un modulo all’altro?

Il selettore della root USB carica dodici moduli, esclude MD e verifica l’assenza di /proc/mdstat prima del passaggio. La RootFS1 `217a0435` conserva RAID1 originale per il soccorso. Il caricamento ordinario passa da S37, dopo il cambio di root. La p1 fornisce md-mod `49d31b94`, distinto da quello nella CPIO. La root è in sola lettura e il kernel non consente lo scaricamento dei moduli. Non esiste un selettore temporaneo già qualificato. Una seconda USB con lo stesso UUID introdurrebbe ambiguità e il problema della p2 aggiornata.

La strategia scelta è una p1 derivata e verificata a freddo, a NOR, DTB e RootFS1 invariati. Per C4 e LDMIA differiscono dieci blocchi da 4 KiB del file più due blocchi di metadati. DIAG-REF usa un blocco dati aggiuntivo e quattro blocchi di metadati complessivi. Indici identici, 49 percorsi verificati ed e2fsck in sola lettura superato. Il vecchio build-raid-modules.sh appartiene a un altro profilo. Si riusa il suo controllo di dipendenze sul catalogo reale.

**Dodici avvii di soccorso ARM926.** Sei nella fixture storica per le due finaliste, sei con il writer esatto `1d6514b5` e le sei librerie della RootFS1 per le tre immagini. Verificati rifiuto della chiave errata e della p2 montata, installazione, ritorno e identità dell’intero disco virtuale con p2 e GPT. Il writer reale non emette la riga aggiuntiva REVIVAL_IMAGES della fixture recente. La verifica indipendente dei byte conserva il vincolo di integrità. Queste prove usano chiavi effimere. Restano distinti il riavvio del NAS, il recupero da interruzione durante la scrittura e l’accettazione delle firme reali.

A ogni esposizione B deve disporre di aggiornamento e ritorno firmati, copia esterna recuperabile e presidio per il soccorso. Verificare identità USB, immagine corrente, avvio nuovo, note kernel e FDT, root, catalogo, personalità RAID1 registrata, servizi, array e protezioni. L’identità del file su disco non esclude un caricamento anticipato. Confrontare anche lo stato live e il digest dei **36 byte binari** di /sys/module/raid1/notes/.note.gnu.build-id e della nota di md_mod. Non basta confrontare la release o la stringa esadecimale dell’ID. Stessi controlli al ritorno a REF. Il [percorso riproducibile](https://github.com/LoreXaI/Revival-OS/tree/30f71ab/tools/raid1-opt-01/root) resta specifico di questo profilo.

## Che cosa misura RC01?

S5 e S7 non isolano il confronto da allocazioni, completamenti e attesa del worker. La [sonda RC01](https://github.com/LoreXaI/Revival-OS/tree/30f71ab/tools/raid1-opt-01/diag) è disattivata all’avvio e separata da tutti i moduli competitivi. Delimita il ciclo sulle pagine con due letture del clock per blocco. Memorizza in RAM gruppi di 64 blocchi, minimo, massimo, somma, volumi, cambi di contesto e superamenti di 1 ms. Il residuo conserva la numerosità vera. La sessione termina alla chiusura o entro la scadenza logica di 12 s. Errori, saturazione, contesto cambiato e campioni incompleti escludono l’interpretazione.

Con blocchi pieni da 64 KiB a 35,976 MiB/s, circa 576 B/s di aggregati contro 36,84 kB/s per evento per blocco e 1,18 MB/s per due eventi per pagina. Il limite è 256 gruppi più intestazione, 16.448 B. Nel guest la misura del riferimento su 231 blocchi (3.696 pagine) ha dato 83,973 ms trascorsi. La parentesi vuota su 220 blocchi ha dato 0,277 ms. Nei due casi nessuna perdita o variazione dei contatori di cambio di contesto. Restano compresi eventuali IRQ. Le dosi sono diverse. Non si può attribuire questo tempo alla sola CPU del confronto.

Sul ferro confrontare REF, DIAG-REF spento, parentesi vuota e spento/attivo/spento a uguale posizione e dose. Misurare il costo complessivo della raccolta, oltre alla latenza del clock. Nessuna promozione della sonda o dei regolatori SIM-08.

## Il risparmio arriva al servizio in ARM926?

**Il check usa meno CPU in entrambi gli ordini. La latenza del lettore concorrente peggiora.** Il guest Linux 6.12.119-opt01 a 100 Hz usa immagini nuove, RAID1 con due membri e metadati 1.0, 130.944 settori logici (63,9375 MiB). Ogni riga è un avvio. Il confronto usa il REF dello stesso ordine. Il costo è la variazione dei tick occupati del sistema, esclusi idle e iowait, divisa per la dose logica. Un tick corrisponde a 0,1564 ms/MiB. Il campionamento di fine lavoro avviene a intervalli di circa 10 ms. La durata del check e i bordi CPU non sono simultanei.

| Ordine | Modulo | Check libero ms CPU/MiB | MiB/s liberi | ms CPU/MiB con limite | MiB/s con limite | Lettore concorrente ms | p95 intervalli ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | REF | 11,26 | 86,97 | 10,48 | 19,63 | 210,126 | 4,996 |
| 1 | BITMAP | 5,79 | 166,51 | 4,85 | 18,65 | 208,949 | 7,135 |
| 1 | C4 | 4,38 | 184,63 | 4,54 | 18,99 | 209,711 | 5,674 |
| 1 | LDMIA | 5,00 | 174,50 | 4,69 | 18,77 | 243,111 | 7,567 |
| 2 | LDMIA | 4,54 | 206,68 | 4,54 | 18,92 | 228,156 | 6,536 |
| 2 | C4 | 4,54 | 198,95 | 4,22 | 18,99 | 222,683 | 6,601 |
| 2 | BITMAP | 5,94 | 150,72 | 6,41 | 18,39 | 225,058 | 6,097 |
| 2 | REF | 11,57 | 84,92 | 10,32 | 19,51 | 221,014 | 5,646 |

* **Pari dose.** Sul check libero C4 risparmia il 61,1% e il 60,8% dei tick occupati, LDMIA il 55,6% e il 60,8%, bitmap il 48,6% in entrambi gli ordini. LDMIA non supera C4 nel costo globale del guest. La velocità libera include gli effetti del backend e del clock virtuale. Per il controllo negativo repair i tick vanno da 62 a 74. L’effetto di C4 cambia segno. Su tutti i 32 tratti risultano 17 settori scritti per membro a intervallo, origine non attribuita.
* **Velocità limitata.** L’impostazione a 16 MiB/s dà velocità superiori al nominale su questo volume breve. Entrambe le finaliste rientrano nella tolleranza del 5% rispetto al REF del proprio ordine. BITMAP nell’ordine inverso perde il 5,75% di velocità e va escluso da questo confronto. Un minor costo CPU può lasciare la banda quasi invariata.
* **Lavoro concorrente.** Il lettore esegue 64 letture dirette da 128 KiB con verifica di ogni byte, tutte con check ancora attivo al riscontro. Il primo intervallo comprende l’avvio del check. Il p95 è il 61º intervallo ordinato. C4 varia la durata del lettore di −0,20% e +0,76%, il p95 di +13,57% e +16,91%. LDMIA allunga la durata del 15,70% e del 3,23%. Il p95 peggiora in sei coppie su sei, con soli due REF condivisi. I massimi hanno segno variabile. Il controllo misura anche la verifica applicativa e il controllo dello stato MD. Resta da distinguere il costo di una maggiore densità di completamenti da quello del dispositivo virtuale. Ripetere a pari avanzamento effettivo prima di attribuire la regressione alla patch.

### Quali guasti sono stati coperti?

I 45 avvii ammessi comprendono otto confronti ordinati, un avvio RC01, le dodici configurazioni della matrice storage, quattro prove aggiuntive con tre e quattro membri per C4 e LDMIA e cinque serie di quattro avvii. Tutti i guasti sono circoscritti a immagini sintetiche.

* Quattro differenze in quattro gruppi da 64 KiB producono 512 settori discordanti sia al check sia al repair in ciascuna versione. Il check conserva entrambe le immagini. Il repair ristabilisce la copia di riferimento. Seguono verifica pulita, annullamento e ripresa, perdita simulata di una copia, lettura degradata, recovery, verifica separata del membro ricostruito, controllo ext4 e riassemblaggio.
* Due serie di errori transitori arrivano allo strato a blocchi. Sul primo membro al settore 34.816 si contano 768 settori discordanti. Sul secondo al settore 132.864, partendo da sync_min 130.816, se ne contano 128. Il check completo successivo risulta pulito in tutti gli otto casi. Il primo tentativo simmetrico sul secondo membro si è arrestato in QEMU LSI ed è escluso. Il contenuto azzerato e le posizioni diverse limitano il risultato. Non è una verifica simmetrica di guasto persistente.
* Una serie controlla scritture con fsync e annullamento a scrittore attivo. Un’altra verifica per ciascuna composizione un trasferimento SMB 3.1.1 cifrato e uno NFSv3 da 8 MiB ciascuno, su loopback con check attivo e confronto dei contenuti. In due prove NFS su quattro manca avanzamento visibile fra i bordi. Questi sono controlli di integrità. La prova fisica richiede il carico da RAM con due macchine distinte.
* Il guest rifiuta il modulo mancante e poi carica con modprobe da un catalogo sintetico. Lo scambio di varianti con vermagic uguale va rifiutato per impronta. Il controllo dei simboli di md-mod sulla p1 reale resta distinto dal caricamento nel guest.



## Il risparmio di CPU migliora le pause del lettore?

**Nel guest dipende dal ritmo della manutenzione.** La prima serie aveva sei aumenti del p95 su sei confronti con due soli riferimenti. Una nuova serie separa il confronto delle pagine dal regolatore. I due ordini usano REF, C4 e LDMIA nel guest strumentato, con 63,9375 MiB di RAID1 e 8 MiB del lettore in 64 richieste da 128 KiB. Ogni richiesta include la verifica. Il carico usa il volume sintetico. La prova SMB fisica da RAM resta distinta.

### Quanto cambia con la sola sostituzione del confronto?

Confronti **C4 contro REF alla stessa politica e allo stesso limite**, senza campionamento supplementare. Ogni coppia riporta andata e ritorno. I tick occupati comprendono entrambi i lavori fino al drenaggio. Il p95 è il quarto valore più alto fra 64. Il p99 coincide col massimo.

| Regolazione nel guest | Tick occupati | Velocità MD | p95 originale | p95 dal lettore pronto |
|---|---:|---:|---:|---:|
| Nativa, limite alto | −51,4 / −47,9% | +104,5 / +90,9% | +24,3 / +0,5% | +27,0 / +5,4% |
| Nativa, 16 MiB/s | −56,3 / −52,8% | −3,3 / −4,2% | +8,5 / −33,5% | +7,3 / −31,1% |
| Frazionaria, 19,5 MiB/s | −68,9 / −80,8% | −0,3 / −0,7% | −26,4 / −59,2% | −29,3 / −59,0% |
| Frazionaria, 78 MiB/s | −44,4 / −53,6% | −2,5 / +0,6% | −31,7 / −17,6% | −27,6 / −11,2% |

Il primo intervallo senza anticipo né campionamento include l’avvio del check. La colonna finale lo fa iniziare quando il lettore è pronto. È una sensibilità retrospettiva. Sposta il secondo risultato libero oltre il 5% e **non cambia il criterio congelato**. Il controllo indipendente ha riletto le dieci console delle serie principale e delle soglie, verificando 120 fasi, 7.680 intervalli, settori, tick e tempi. I confronti interni al frazionario quantificano il contributo del modulo con quella politica. Confrontare direttamente frazionario a 19,5 e nativo a 16 cambia anche il regolatore. Il limite di 78 con C4 perde l’8,2 e il 7,2% di velocità rispetto al nativo libero REF, fuori tolleranza anche se migliora il lettore.

A 19,5, LDMIA contro REF con la stessa politica riduce il p95 dal lettore pronto del 48,3 e 43,4% senza campionamento. Con soli 10–18 tick occupati nelle quattro misure C4 e LDMIA, un tick pesa dal 5,6 al 10%. Una graduatoria fra i due basata solo su questi tick sarebbe fragile.

### Il rilevatore di contesa perde le richieste?

Nella serie principale libera con campionamento, al termine del lettore REF ha completato 204 e 228 blocchi da 64 KiB, C4 448 e 474, LDMIA 420 e 484. La manutenzione accelera anche durante il servizio. La soglia quattro di `md_sync_may_continue` vale 512 settori per RAID1. Durante il lettore C4 entra nel controllo 131 e 141 volte contro 47 e 61 per REF. L’ipotesi di una perdita sistematica del controllo per effetto della sola ottimizzazione è indebolita. La misura istantanea di I/O pendente può mancare lavoro già concluso, che il codice verifica anche con il contatore dei settori.

In una seconda matrice, solo nel guest, la soglia è 1, 2, 4 o 8. In corsa libera senza campionamento il lettore con C4 a soglia quattro richiede 203,1 e 197,4 ms. A due passa a 267,8 e 243,1 ms, a uno a 238,7 e 239,1 ms, a otto a 232,9 e 250,9 ms. Una riduzione del solo p95 in qualche cella non giustifica cambiare la soglia. Restano distinti il moltiplicatore del controllo, la barriera RAID1 e le code dei dischi.

### Quanto pesa chi misura?

Con lo stesso eseguibile, leggere lo stato a ogni richiesta oppure soltanto all’ultima modifica anche la schedulazione. Nei due ordini il p95 mediano di C4 passa da 6,32 a 4,23 e da 5,05 a 4,70 ms. Con REF passa da 5,14 a 4,27 e da 5,92 a 3,77 ms. Il secondo confronto senza osservazioni intermedie lascia C4 sopra REF. L’osservatore pesa, ma la spiegazione esclusiva non supera entrambi gli ordini.

Due moduli di sola diagnosi contano 217 letture con barriera presente su 384 durante le sei fasi con check, zero ingressi nel ramo di attesa di `wait_read_barrier`. Restano possibili le attese del produttore MD. Separare le due direzioni evita di attribuire ogni pausa direttamente a una barriera del lettore.

[Protocolli e riduttori](https://github.com/LoreXaI/Revival-OS/tree/745777e/tools/raid1-opt-01/guest/pacing) · [Controverifica](https://github.com/LoreXaI/Revival-OS/blob/745777e/tools/raid1-opt-01/paired.py) · [retro.json](evidence/raid1-opt-01/v4/retro.json) · [main.json](evidence/raid1-opt-01/v4/main.json) · [grid.json](evidence/raid1-opt-01/v4/grid.json) · [supplement.json](evidence/raid1-opt-01/v4/supplement.json) · [paired.json](evidence/raid1-opt-01/v4/paired.json) · [manifest.json](evidence/raid1-opt-01/v4/manifest.json) · [SHA256SUMS.txt](evidence/raid1-opt-01/v4/SHA256SUMS.txt)

[Chi ottiene il core dopo un drenaggio?](raid1-opt-01-drenaggi.md) Nuova analisi del lettore e dei limiti delle cessioni nel solo guest.

## Perché il primo tentativo sulla 96 è escluso?

**mixed96-01 · Check avviato e annullato prima di READY. Nessun GET.** Il primo bordo ha attestato la nota del modulo REF caricato e i membri a 24 e 22 °C. Al successivo è bastata una connessione NFS a vietare la prova. Il registro del PC ha identificato due riattivazioni dell’automount da parte di gvfsd-recent dopo 3,005 e 1,102 s. La seconda è stata rilevata localmente prima di interrogare il NAS. La pausa temporanea del solo servizio dei recenti, con ripresa autonoma verificata anche su guasti sintetici, ha permesso il riscontro a zero connessioni e 27 e 25 °C. Autofs conservato.

Il custode ha ricevuto conferma di avvio in 4,381 s. Dopo altri 35,340 s la guardia ha fermato l’assestamento. La fase viene selezionata **prima** di eseguire il controllo, il veto è registrato **dopo** il ritorno. Il superamento apparente dei 35 s non costituisce una prova di READY. L’ultimo aggiornamento termico osservato precede il veto di 31,508 s e risulta ancora lo stesso nei due controlli successivi. La causa resta indeterminata fra proprietà, identità, calendario e protezioni. Non c’è base per attribuirla a temperatura, rinnovo o prestazioni del RAID.

B ha attestato la cancellazione del solo check posseduto, 5,499 s fra richiesta e rilascio, due controlli idle, ritiro della RAM e ripresa del processo originale. Credenziale revocata. Il listener non è mai stato creato. A ha verificato i 19 file sigillati. Fra l’ultimo bordo inattivo precedente e il primo successivo risultano 22.453 letture dei membri e 22.442 IRQ storage. Ciascun membro conta 2.704.128 settori letti e quattro settori scritti in più, con contatori logici di md0 invariati. Il varco comprende avvio e annullamento, senza localizzazione delle scritture. Non stimare velocità a regime né raggruppamento EDMA da questi delta.

Da questo primo veto deriva la richiesta di codici di veto disgiunti, senza cambiare condizioni, soglie o numero di letture, e nuova ammissione. Restano sospesi esposizione delle p1 sperimentali e aggiornamento di SIM-08.

[Verifica del veto](https://github.com/LoreXaI/Revival-OS/blob/319cf6d/tools/raid1-opt-01/settling.py) · [veto.json](evidence/raid1-opt-01/v2/veto.json) · [admissions.json](evidence/raid1-opt-01/v2/admissions.json) · [manifest.json](evidence/raid1-opt-01/v2/manifest.json) · [SHA256SUMS.txt](evidence/raid1-opt-01/v2/SHA256SUMS.txt)


## Che cosa distingue il secondo veto?

**mixed96-02 · Il check originale ha raggiunto READY. La guardia ha fermato la prova durante l’ammissione di SMB, prima di aprire il listener.** Gli stessi controlli con codici di esito distinti hanno superato 38 verifiche ARM offline. La nuova ammissione ha rilevato 27 e 26 °C e nessuna connessione SMB o NFS. La verifica indipendente copre i 19 file della custodia e i sei dell’ammissione. Mancano ancora le misure simultanee.

| Evento | Secondi dall’avvio del NAS | Interpretazione |
|---|---:|---|
| GO e conferma | 48.154,928 → 48.159,313 | 4,385 s fino alla risposta |
| READY | 48.200,159 | 40,846 s di assestamento dopo la conferma |
| Veto e richiesta di annullamento | 48.211,738 → 48.211,739 | Seconda verifica della protezione fallita dopo 11,579 s da READY |
| Controllo di ammissione del client | 48.212,15 → 48.212,66 | Scarto apparente di +412 ms rispetto al veto |
| Rilascio | 48.218,578 | Annullamento del check posseduto verificato |

Il custode usa CLOCK_MONOTONIC, il controllo del client usa l’uptime del NAS in centesimi di secondo, basato su CLOCK_BOOTTIME. Lo scarto fra i clock non è stato misurato simultaneamente. La collocazione del controllo durante l’annullamento è plausibile, senza certezza dell’ordine al millisecondo. Nel riduttore v3, `guard_to_edge_ms` è questa differenza grezza.

Le due osservazioni di protezione riportano entrambe modalità normale, con identificativi diversi. Nel secondo riscontro concordano stato, storico e ricevuta. La generazione inizia dalla richiesta in [enqueue](https://github.com/LoreXaI/Revival-OS/blob/c2d0cab/buildroot/full-system/storage-protection/generation.h#L99), con correzione monotona possibile. Il valore della seconda corrisponde a circa 48.211,526 s sulla scala di avvio. Usarlo come istante di pubblicazione anticiperebbe indebitamente la prova di completamento. Il dato termico risale ancora a 48.193 s. Anche [la verifica di capacità](https://github.com/LoreXaI/Revival-OS/blob/c2d0cab/buildroot/full-system/storage-events/revival-storage-events#L15) può rivalutare dati in cache.

Il codice `owned storage-gate-token` localizza il secondo controllo. Restano compatibili una transazione pendente, una prova già cambiata o un errore di rilettura. L’errore aggregato della successiva richiesta del client non identifica una seconda causa. Per distinguere gli esiti occorre separare lettura, validità e uguaglianza della prova nella medesima verifica, senza registrare la credenziale di transazione. Conservare il veto a ogni discontinuità. Non attribuire retrospettivamente questo meccanismo al primo tentativo.

I due controlli finali confermano array inattivo, nessun degrado, discordanza o errore ext4. Fra i bordi inattivi più vicini si contano 28.441 letture e 28.420 IRQ storage, con 3.678.848 settori letti e quattro scritti in più per membro. I contatori logici di md0 sono invariati. L’origine delle scritture resta aperta. Questo intervallo include le transizioni. B ha ritirato l’area in RAM, rilasciato la pausa dei recenti e verificato il ritorno del PC con il solo automount.

[Riduzione indipendente](https://github.com/LoreXaI/Revival-OS/blob/c59b1a6/tools/raid1-opt-01/owned.py) · [owned.json](evidence/raid1-opt-01/v3/owned.json) · [manifest.json](evidence/raid1-opt-01/v3/manifest.json) · [SHA256SUMS.txt](evidence/raid1-opt-01/v3/SHA256SUMS.txt)


## Come distinguere il terzo arresto da un errore MD?

**mixed96-03 · Nessun avvio del check e nessun GET.** Il secondo dei due campioni a riposo ha restituito il codice 55. La richiesta è durata 6,692 s sul PC, pausa di cinque secondi inclusa. L’esito accorpa l’ultima lettura termica e la seconda verifica della stessa prova di protezione. I codici più fini del custode MD, provati su ARM per dieci casi accoppiati, sono successivi a questo punto e non sono entrati in funzione.

Il primo campione valido è informativo. All’ammissione la pubblicazione portava il tempo 48.987 s, con attributi dei dischi del secondo 48.974 a 28 e 26 °C. Al primo campione, la parte intera di 49.035,16 s meno 28 s di età colloca una pubblicazione intermedia a **49.007 s**. Entrambi gli attributi hanno ancora 61 s di età. Il campione fallito non è disponibile. Proiettare una cadenza osservata di 32–33 s dal dato più recente porterebbe a 49.039–49.040 s, vicino alla seconda lettura. Non prova che ci sia stato un rinnovo, né che abbia causato il veto.

Il [servizio termico](https://github.com/LoreXaI/Revival-OS/blob/c2d0cab/buildroot/thermal-autonomy/stable/thermal-checkpoint.sh#L278) pianifica il prossimo tentativo dopo 30 s. La p1 conserva anche il campione ogni cinque minuti e la verifica degli eventi ogni minuto. Il solo tempo dell’ultima pubblicazione non permette di prevedere un intervallo libero da rivalutazioni. Il prossimo controllo utile è distinguere i motivi del rifiuto anche nella telemetria di ammissione e durante il servizio, mantenendo tutte le verifiche di coerenza.

La prima ricevuta attesta l’interruzione. Il riscontro passivo e il rilascio successivo attestano separatamente array inattivo, limiti di sistema, zero errori e ritiro dei soli file temporanei del turno. Sul PC è ripartito il processo originario dei recenti. Sono verificabili otto elementi del manifesto, il bordo iniziale e le due ricevute finali. I tre tentativi restano esclusi dalle previsioni di servizio.

[Riduttore e verifica del rientro](https://github.com/LoreXaI/Revival-OS/blob/d10183b/tools/raid1-opt-01/admission.py) · [prearm.json](evidence/raid1-opt-01/v5/prearm.json) · [manifest.json](evidence/raid1-opt-01/v5/manifest.json) · [SHA256SUMS.txt](evidence/raid1-opt-01/v5/SHA256SUMS.txt)


## Perché il quarto GET si è fermato dopo 12 MiB?

**mixed96-04 · La finestra del banco ha lasciato al GET 1,708 s.** Sulla 96 originale la custodia ha raggiunto READY e Samba ha avviato il trasferimento. Il limite di 17,5 s preso dalla prova isolata comprendeva anche la preparazione con le sonde già attive. Il primo tentativo di ammissione di questo turno era stato escluso per attributi vecchi di circa 738 s. Al successivo i due campioni avevano circa 59 s e indicavano 29 e 27 °C.

| Punto osservato | Secondi dal primo lettore di controllo sul PC |
|---|---:|
| Inizio del GET, dopo 4,854 s impiegati dal solo ultimo controllo sul check | 15,792 |
| Dodicesima consegna da 1 MiB | 17,476 |
| Invio della tredicesima richiesta | 17,476 |
| Primo arresto dei lettori | 17,502 |
| Ricezione del veto della custodia MD | 33,306 |

Le due scadenze si distinguono sullo stesso clock monotono. La tredicesima richiesta è rimasta senza esito registrato. Mancano fine, impronta integrale e verifica conclusiva del servizio. **Nessuna stima di banda o di periodicità** da questa frazione. La prossima finestra deve coprire preparazione, tutti i dati e controlli conclusivi, comprese le scadenze interne dei lettori. Le previsioni sul lavoro utile restano invariate.

Il successivo veto `owned storage-gate-bits` segue il primo arresto di 15,804 s. Le tre revisioni conservate sono normali con cinque bit a zero. La seconda è stata accodata circa 74 ms prima del veto sul tempo del NAS. Lo stato della coda esattamente a quell’istante resta ignoto. Il controllo finale non ha confermato una coda quieta. Il rinnovo degli attributi da 49.819 a 50.050 s è un altro possibile fattore di disturbo.

L’annullamento del check è verificato e le due letture finali danno RAID inattivo. Il listener è terminato alla chiusura del canale, ma la verifica contestuale è scaduta. **Un riscontro passivo separato** ha confermato stesso avvio e modulo, due membri presenti, nessun errore, nessuna connessione o ascolto sulla porta di prova e assenza delle sei aree temporanee. Questo chiude il rientro e lascia esclusa la misura.

[Riduttore](https://github.com/LoreXaI/Revival-OS/blob/f9ad356/tools/raid1-opt-01/prefix.py) · [prefix.json](evidence/raid1-opt-01/v7/prefix.json) · [manifest.json](evidence/raid1-opt-01/v7/manifest.json) · [SHA256SUMS.txt](evidence/raid1-opt-01/v7/SHA256SUMS.txt)


## Quanto avanza il RAID durante il GET della 96?

**mixed96-05 · Trasferimento completo e integro. La velocità RAID nei soli 7,708 s del GET rimane indeterminata.** Il PC ha ricevuto 49 MiB a **6,357 MiB/s**, sotto entrambi i riferimenti isolati a 1 MiB (12,35 e 10,72). Il controllo finale esterno è fallito dopo il trasferimento. La misura resta descrittiva e non entra nella selezione delle patch.

| Intervallo sul TS-419P+ | Durata | Lavoro MD | Velocità MD | CPU occupata |
|---|---:|---:|---:|---:|
| Check isolato PHY-01, solo-03 | 47,87 s | 1.722,19 MiB | 35,98 MiB/s | 100% |
| Preparazione prima del GET, mixed96-04 | 45,70–45,82 s | 1.002,44 MiB | 21,88–21,94 MiB/s | 100% |
| Preparazione prima del GET, mixed96-05 | 49,56–49,69 s | 1.045,31 MiB | 21,04–21,09 MiB/s | 100% |
| Intervallo che comprende i dati, mixed96-05 | 22,30–22,42 s | 493,75 MiB | 22,02–22,14 MiB/s | 100% |

Il check rallenta già nella preparazione. Il tratto del quarto tentativo ricade nella regione logica del check isolato, su un’esposizione diversa. Il tempo utente passa dal 6,92% al 28,87% e le letture complessive dei membri per MiB logico da 16,84 a 9,12. Includere il costo della strumentazione, dell’avvio dei servizi e dei controlli rende impropria l’attribuzione del delta al solo SMB. Nel quinto tentativo i due membri completano 2.721 letture ciascuno nella finestra che racchiude i dati, con 5.442 IRQ storage aggregati, zero scritture e zero iowait. Le letture dei membri si sovrappongono. La finestra comprende anche i controlli circostanti. La previsione congiunta su SMB e MD resta aperta.

Il GET da RAM ha completato 49 READ cifrate da 1 MiB, SMB 3.1.1 QD1. Il primo dato arriva dopo 153,44 ms. Sui 48 intervalli interni la mediana è 147,21 ms, il p95 262,02 ms e il massimo 294,34 ms. Nessuna pausa da 500 ms. Sul socket osservato, in 19,122 s inclusi i controlli, il NAS non ha incrementato i contatori di ritrasmissione. Il PC ha registrato dieci ritrasmissioni in più, per 1.105 byte. I tempi delle singole ritrasmissioni sono ignoti. Vedi la [controverifica in OPT-02](raid1-opt-02.md#quanto-tempo-richiede-il-censimento). Le ultime quattro consegne superano 200 ms. Con massimi locali stretti e senza estremi rimane la READ 48. A 150 ms compaiono 14, 16, 18, 21, 23, 29, 37 e 48. Solo due distanze consecutive rientrano fra 0,90 e 1,10 s. Manca la sequenza richiesta di quattro picchi della prova prospettica. Un singolo GET non esclude il meccanismo SIM-08. Il worker Samba accumula 2.020 ms CPU nella parentesi leggermente più larga.

### Come sono stati separati i limiti del banco?

Un’unica lettura diretta di 4 KiB di metadati con dischi già in rotazione ha prodotto otto settori letti e zero scritti. Il successivo campionamento ordinario ha fornito attributi nuovi a 29 e 27 °C. Restano le due ammissioni distanziate di almeno 300 s. È stata rimossa l’attesa supplementare dopo la chiusura dell’esperimento precedente.

Il limite del lavoro applicativo, misurato dal primo osservatore, passa da 17,5 a 42 s, quello del supervisore da 25 a 50 s e quello dei lettori da 30 a 55 s. Restano 20 s per il GET, 90 per il listener e 210 per la custodia MD, con riserve di 10 e 30 s. Il GET va da +17,105 a +24,813 s e il trasporto termina a +35,521 s. Entrambi i controlli successivi alla consegna passano, con 10 campioni salute e 36 IRQ. L’impronta del file riletto è `aad1a238b705cba837f47119f42a40f58d4271ebc33fff0be04eed37bc908c62`.

**Limite del rientro.** Il processo del listener termina normalmente. La verifica della rimozione via trasporto scade. Nel controllo esterno F0 la lettura PIC in cache è `unknown`, mentre il sensore termico risulta valido e la protezione corrente normale. La causa del timeout non è isolata. La custodia annulla il proprio check, conferma il rilascio e osserva due intervalli inattivi. Il riscontro indipendente verifica stesso avvio, RAID sano, porta libera e sei aree assenti. Fra il campione successivo ai dati e l’inattività risultano quattro settori scritti per membro senza incremento sul volume logico, origine ignota. Il rientro accertato separatamente non cambia i due esiti negativi di ammissione del turno.

[Riduttore GET](https://github.com/LoreXaI/Revival-OS/blob/ed17907/tools/raid1-opt-01/observed.py) · [Confronto della preparazione](https://github.com/LoreXaI/Revival-OS/blob/ed17907/tools/raid1-opt-01/setup_cost.py) · [observed.json](evidence/raid1-opt-01/v9/observed.json) · [setup.json](evidence/raid1-opt-01/v9/setup.json) · [manifest.json](evidence/raid1-opt-01/v9/manifest.json) · [SHA256SUMS.txt](evidence/raid1-opt-01/v9/SHA256SUMS.txt)

## Come si verifica il primo avvio C4?

**Sul NAS la root USB è passata da REF a C4.** Il controllo ha riletto p1 `65e2d0f0` e la nota del modulo RAID1 in esecuzione `44063455` dopo il cambio di avvio. Il kernel, FDT, GPT e la nota del modulo MD coincidono con il riferimento. La NOR è rimasta intatta. La 96 `b4a5403a` resta il riferimento recuperabile.

B ha archiviato sul PC il pacchetto terminale prima di liberare lo spazio. Su p2 erano disponibili 179.000 KiB per una direzione che richiedeva 167.318 KiB. Ogni aggiornamento firmato pesa 77.278.208 B. I pacchetti di ritorno restano fuori dal NAS. Il tempo di 70 s concesso dal primo avvio al ripristino dei servizi è scaduto. ReadyMedia era in esecuzione nel censimento precedente ma ha avvio automatico disabilitato. Il comando ordinario di avvio ha ripristinato il servizio conservando la politica. aMule fermo e rTorrent attivo come prima. La ricevuta del secondo controllo conserva il ripristino distinto dal primo esito.

Per il passaggio diretto fra finaliste, due ulteriori avvii di soccorso ARM926 hanno installato LDMIA e ripristinato C4. Il writer `1d6514b5` ha riletto entrambe le immagini, conservato p2 e GPT e respinto una firma errata e due tentativi con p2 montata. Per riprodurre questo arco usare la stessa [procedura di soccorso](https://github.com/LoreXaI/Revival-OS/blob/9df70cd/tools/raid1-opt-01/root/README.md) con LDMIA come destinazione e sostituire i due riferimenti `P1["REF"]` con `P1["C4"]` in una copia isolata di `rescue96.py`, passando `C4.ext4` come immagine iniziale. Il rollback interno di C4 → LDMIA riconduce a C4. Il ritorno ordinario da LDMIA alla 96 richiede il pacchetto distinto LDMIA → REF.

Il [riduttore del check](https://github.com/LoreXaI/Revival-OS/blob/9df70cd/tools/raid1-opt-01/solo.py) ricava dai 21 file di solo-03 una dose logica di 1.722,1875 MiB e 4.786 tick occupati, ossia 27,790 ms CPU/MiB. Include tutta la CPU di sistema nella finestra. Per il confronto usare la stessa definizione sulle varianti, distinguendo la regione letta e il carico dei servizi.

[Verifica di avvio](https://github.com/LoreXaI/Revival-OS/blob/9df70cd/tools/raid1-opt-01/root/transition.py) · [ref-c4.json](evidence/raid1-opt-01/v11/ref-c4.json) · [rescue-direct.json](evidence/raid1-opt-01/v11/rescue-direct.json) · [ref.json](evidence/raid1-opt-01/v11/ref.json) · [manifest.json](evidence/raid1-opt-01/v11/manifest.json) · [SHA256SUMS.txt](evidence/raid1-opt-01/v11/SHA256SUMS.txt)

## Quando il ricambio dello stato interrompe la misura?

**C4 · Quattro tentativi esclusi.** I dati distinguono un problema del lettore da una regressione attribuibile alla patch. Per due tentativi la causa precisa resta aperta.

| Tentativo | Evidenza conservata | Limite |
| --- | --- | --- |
| Solo 01 | Codice 53 in apertura a riposo, prima dell’avvio del custode. Rimozione dei file verificata separatamente | Stato termico o seconda verifica della stessa pubblicazione |
| Solo 02 | Dopo 35,679 s da READY il custode segnala `owned-state`. Fra l’ultimo dato e il rientro cambiano gli attributi termici | La vicinanza temporale non prova il motivo. Nessuna finestra completa |
| Solo 03 | Un campione valido, poi codice 114. La pubblicazione cambia durante la lettura del secondo | Due estremi validi necessari per stimare il lavoro |
| Misto 01 | Cambio di pubblicazione durante l’assestamento a +26,672 s dalla conferma di avvio | Nessun GET partito |

Dove il lavoro era partito, il custode ha annullato il proprio check, verificato il rilascio e osservato due campioni inattivi. Il lettore privato successivo scarta un campione passivo attraversato da un ricambio e consente una nuova lettura completa entro lo stesso budget. Entrambe le prove devono essere valide, con revisione crescente, tempo non decrescente, cinque bit grezzi a zero e cinque valori di ultima attivazione identici. La nuova lettura deve iniziare sulla versione appena trovata e chiudersi coerentemente. Restano vincolanti i controlli di proprietà, identità, calendario e protezione. Una richiesta pendente, un overflow, un errore, un secondo cambio o un’attivazione intermedia registrata fermano il turno. Nessun comando di avvio o annullamento viene ripetuto.

Sono passati 38 casi a riposo e 38 sotto check con dati sintetici e shell ARM, più 17 sul percorso del custode. L’intervento riguarda il solo osservatore di laboratorio. Il servizio di protezione della candidata rimane invariato. Le riletture ammesse vanno conteggiate perché costano CPU e spostano il tempo dei campioni.

[Riduttore delle esclusioni](https://github.com/LoreXaI/Revival-OS/blob/dd26275/tools/raid1-opt-01/c4_admission.py) · [c4-veto.json](evidence/raid1-opt-01/v12/c4-veto.json) · [manifest.json](evidence/raid1-opt-01/v12/manifest.json) · [SHA256SUMS.txt](evidence/raid1-opt-01/v12/SHA256SUMS.txt)

## Quante letture risparmia il check con C4?

Sul TS-419P+ il primo check isolato C4 valido **quasi raddoppia l’avanzamento (+95,23%) e riduce del 48,87% il tempo CPU globale per MiB**. Il core resta saturo. Sono due finestre su avvii diversi, a limiti nativi invariati, senza client, ciascuna con nove campioni a regime e due a riposo per lato. Entrambi i check dedicati sono stati annullati con conferma e rientro. Nessuna rilettura passiva scartata con C4. Il confronto non misura il solo predicato né un intero check.

| Misura | REF · PHY-01 r2 solo-03 | C4 · solo-04 |
|---|---:|---:|
| Finestra e avanzamento | 47,87 s · 1.722,19 MiB | 49,43 s · 3.471,75 MiB |
| MiB/s logici | 35,976 | 70,236 |
| CPU occupata · ms/MiB | 100% · 27,790 | 99,76% · 14,209 |
| Letture · fusioni | 29.006 · 26.112 | 28.101 · 82.995 |
| KiB per lettura · equivalenti da 64 KiB | 121,63 · 1,90 | 253,04 · 3,95 |
| Letture/s · per MiB | 605,93 · 16,843 | 568,50 · 8,094 |
| IRQ storage totali · al secondo · per MiB | 28.998 · 605,77 · 16,838 | 27.864 · 563,71 · 8,026 |
| (Letture + fusioni) / MiB logico | 32,005 | 32,000 |

| Disco del membro | Settori letti | Letture | Fusioni | ms pesati | Profondità media | Letture/s | Letture/MiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| REF 1 | 3.528.576 | 14.501 | 13.059 | 29.156 | 0,609 | 302,92 | 8,42 |
| REF 2 | 3.527.424 | 14.505 | 13.053 | 30.699 | 0,641 | 303,01 | 8,42 |
| C4 1 | 7.110.656 | 14.062 | 41.486 | 117.368 | 2,374 | 284,48 | 4,05 |
| C4 2 | 7.110.656 | 14.039 | 41.509 | 121.927 | 2,467 | 284,02 | 4,04 |

I settori valgono 512 B. I MiB al denominatore sono logici. Il conteggio IRQ è condiviso e compare una volta sola. Il rapporto IRQ/lettura cambia poco, da 1,000 a 0,992. Non dimostra coalescenza SATA. Durante le finestre zero scritture ai membri e nessun I/O ordinario sul volume MD. Fra ultimo campione e primo riposo si aggiungono quattro settori scritti per membro su entrambi gli avvii, di origine indeterminata.

Il progresso comune è limitato a 3.273.024–3.331.840 KiB, appena 57,4375 MiB senza bordi coincidenti. Nessun conteggio interpolato né equivalenza fra progresso MD e LBA su disco. La profondità è stimata dividendo la variazione dei millisecondi pesati per la durata in millisecondi. In [part_stat.h](https://github.com/gregkh/linux/blob/v6.12.119/include/linux/part_stat.h#L60-L80) le somme includono il contributo delle partizioni sul disco padre, mentre il contatore istantaneo è locale. Gli zeri di `stat[8]` nei nove campioni del disco non escludono lavoro sulla partizione. [Origine dei tempi](https://github.com/gregkh/linux/blob/v6.12.119/block/genhd.c#L979-L1020).

### Sono necessariamente quattro BIO per richiesta?

No. La [0009](https://github.com/LoreXaI/Revival-OS/blob/6a6e1b1/buildroot/board/ts419/patches/linux/0009-md-check-depth-4.patch) sul check ARM usa 4 × 128 settori come soglia per esaminare la contesa sopra il minimo. Non impone la profondità 4. La barriera RAID1 ha `RESYNC_DEPTH=32` e `raid1_sync_request` costruisce BIO fino a 64 KiB. Il produttore apre un plug e il worker libera il buffer prima di segnalare il completamento nel caso sano. Un confronto più veloce può quindi cambiare quando il produttore torna a emettere e quando si svuota il plug.

[blk_mq_submit_bio](https://github.com/gregkh/linux/blob/v6.12.119/block/blk-mq.c#L2955-L2970) tenta la [fusione nel plug per coda](https://github.com/gregkh/linux/blob/v6.12.119/block/blk-merge.c#L1187-L1210) e poi quella dello scheduler, qui mq-deadline. La [soglia di 128 KiB](https://github.com/gregkh/linux/blob/v6.12.119/block/blk-mq.c#L1375-L1400) interviene all’aggiunta di una nuova richiesta. Un BIO assorbito può far crescere la richiesta già presente oltre tale soglia. Il contatore di fusioni unisce più vie, incluse fusioni fra richieste.

Negli ultimi due intervalli C4 le medie per membro superano 256 KiB. Nell’ultimo sono **315,32 e 318,34 KiB**. Il controesempio riproducibile assume sole unità intere da 64 KiB. In ogni intervallo ricostruisce le stesse letture e gli stessi settori con taglie da 2, 3 o 5 unità oppure con 3, 4 o 5. Nel primo caso le richieste da quattro sono zero, nel secondo sono 11.196 e 11.193. Il saldo ai bordi concilia le fusioni registrate prima della conclusione delle letture. I due esempi illustrano un limite dei contatori. Non ricostruiscono la sequenza congiunta delle due code.

Per discriminare la causa nel guest REF, C4 e R servono taglie finali al dispatch, motivi di svuotamento, tempi di restituzione dei buffer, pause del produttore e lavoro emesso fra due drenaggi. Variare una sola leva alla volta. Un gruppo logico da 256 KiB in R-ML-01 potrebbe arrivare ai due dischi frazionato o accorpato ad altro lavoro. Prima di attribuire il risultato alla cessione, confrontare con e senza cessione a volume, geometria e tasso effettivo equivalenti.

**SMB su C4 resta aperto.** Il bordo 06 è escluso per cambio della prova di protezione. Con il bordo 07 il tentativo mixed-02 ha restituito `start lock` prima dell’ACK, senza check o GET. Lo stato finale del lanciatore era indeterminato. B ha confermato separatamente RAID inattivo, assenza di errori, ritiro dei file propri e ripresa del processo desktop. Nessuna stima del vantaggio applicativo da questo tentativo.

[Codice della riduzione](https://github.com/LoreXaI/Revival-OS/blob/6a6e1b1/tools/raid1-opt-01/aggregation.py)

[REF.json](evidence/raid1-opt-01/v13/REF.json) · [C4.json](evidence/raid1-opt-01/v13/C4.json) · [REF-io.json](evidence/raid1-opt-01/v13/REF-io.json) · [C4-io.json](evidence/raid1-opt-01/v13/C4-io.json) · [aggregation.json](evidence/raid1-opt-01/v13/aggregation.json) · [witness.json](evidence/raid1-opt-01/v13/witness.json) · [manifest.json](evidence/raid1-opt-01/v13/manifest.json) · [SHA256SUMS.txt](evidence/raid1-opt-01/v13/SHA256SUMS.txt)

### L’aumento della taglia richiede C4?

Nei dati originali della 96 la taglia sale anche prima del GET, senza cambiare confronto. A posteriori si può confrontare un tratto di progresso interamente contenuto nei due intervalli di preparazione. Il carico di allestimento comprende listener e osservatori. I due turni restano esclusi dalla qualifica prestazionale.

| REF | Progresso da–a (KiB) | MiB | Letture | IRQ | KiB/lettura |
|---|---:|---:|---:|---:|---:|
| Isolato, tratto interno | 2.022.400–2.881.152 | 838,625 | 13.921 | 13.919 | 123,34 |
| Prima del GET 04 | 1.855.168–2.881.664 | 1.002,438 | 9.147 | 9.147 | 224,36 |
| Prima del GET 05 | 1.896.320–2.966.720 | 1.045,313 | 9.884 | 9.883 | 216,59 |
| Finestra che include il GET 05 | 2.966.720–3.472.320 | 493,750 | 5.442 | 5.442 | 186,21 |

Anche assegnando tutte le letture delle finestre di preparazione al tratto interno si ottengono al massimo 10,91 e 11,79 letture/MiB contro 16,60. Sono limiti contabili riferiti al progresso osservato. I campioni leggono i contatori in sequenza e il margine finale del turno 04 è appena 512 KiB. Eliminando l’ultimo intervallo interno restano 9.978 letture in 613,813 MiB, ancora più delle due finestre più ampie prese singolarmente. Questo indebolisce una spiegazione basata sulla sola zona. La causalità fra contesa, restituzione dei buffer e durata del plug richiede osservazioni ai rispettivi punti. Il GET da 7,71 s occupa soltanto parte dei 22,37 s dell’ultima riga.

## Come si identifica la variante ARM sul NAS?

Il secondo aggiornamento firmato ha sostituito C4 con LDMIA al riavvio. La risposta del writer conferma la presa in carico. Sul nuovo avvio sono stati verificati p1 `fa8d7e51`, nota del modulo caricato `a004b288`, nota md-mod `e2596268`, kernel, FDT e GPT invariati, p2 montata e stato finale installed. Media è tornato in esecuzione mantenendo l’avvio automatico disabilitato. Il riscontro dell’avvio è indipendente dalla misura di velocità.

[C4-LDMIA.json](evidence/raid1-opt-01/v14/C4-LDMIA.json) · [setup-io.json](evidence/raid1-opt-01/v14/setup-io.json) · [manifest.json](evidence/raid1-opt-01/v14/manifest.json) · [SHA256SUMS.txt](evidence/raid1-opt-01/v14/SHA256SUMS.txt)

## LDMIA supera C4 a parità di aggregazione media?

**In questo ordine il check isolato raggiunge 78,04 MiB/s con LDMIA contro 70,24 con C4.** Il tempo CPU per MiB cala ancora del 10,14% rispetto a C4. Il guadagno incrementale equivale a 5,19 punti del costo REF, sopra i due punti fissati come primo criterio. Manca la verifica di ripetibilità e dispersione fra ordini.

| Misura sul NAS | REF | C4 | LDMIA |
|---|---:|---:|---:|
| MiB/s logici | 35,976 | 70,236 | 78,037 |
| ms CPU/MiB | 27,790 | 14,209 | 12,768 |
| Risparmio globale su REF | — | 48,87% | 54,06% |
| KiB per richiesta completata | 121,63 | 253,04 | 251,53 |
| Letture/s · per MiB | 605,93 · 16,843 | 568,50 · 8,094 | 635,35 · 8,142 |
| IRQ storage/s · per MiB | 605,77 · 16,838 | 563,71 · 8,026 | 628,41 · 8,053 |
| Profondità media per disco | 0,61 / 0,64 | 2,37 / 2,47 | 3,49 / 3,57 |

LDMIA ha completato 3.865,1875 MiB in 49,53 s, CPU 99,66%, iowait 0,02%. Il contatore condiviso registra 31.125 IRQ. Su 31.469 letture le fusioni sono 92.195. L’incremento di velocità su C4 (+11,11%) si accompagna a più richieste al secondo, con taglia media leggermente inferiore e più lavoro in coda. La media da sola non esclude un cambiamento della distribuzione. L’occupazione resta compatibile con il limite CPU. Non abbiamo una misura isolata del costo di confronto nel kernel, della banda DRAM o del margine SATA.

| Disco LDMIA | Settori | Letture | Fusioni | ms pesati | Letture/s | Letture/MiB |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 7.916.672 | 15.734 | 46.111 | 172.780 | 317,67 | 4,071 |
| 2 | 7.913.984 | 15.735 | 46.084 | 177.002 | 317,69 | 4,071 |

La prima ammissione LDMIA ha rilevato una connessione NFS, la successiva un ricambio di stato. La coppia seguente comprendeva il passaggio dall’attesa dell’orologio al calendario attivo. Due controlli sullo stesso calendario operativo hanno permesso la prova. Durante la misura il sesto campione ha richiesto una singola rilettura passiva (codice 74). Le due metà danno risparmi su REF del 53,86 e 54,28%. Nessuna scrittura ai membri durante la finestra. Fra l’ultimo campione e il primo riposo si aggiungono quattro settori per disco senza avanzamento delle scritture logiche, origine indeterminata. Annullamento verificato e file temporanei ritirati.

**Regione comune.** Il progresso 3.231.168–7.189.120 KiB di LDMIA include tutto il tratto C4. Restringendo ciascun braccio ai campioni interi nella regione condivisa, C4 conserva 3.471,75 MiB a 70,24 MiB/s e 253,04 KiB/lettura. LDMIA conserva 2.864,9375 MiB (3.741.696–6.675.392 KiB) a 76,87 MiB/s e 254,96 KiB/lettura. Nessuna coppia di estremi identici. Il tratto interno LDMIA dura 37,27 s e serve solo da controllo descrittivo. Tra REF e LDMIA l’intersezione è di appena 98,3125 MiB.

### Come cambiano le previsioni temporali?

Il [riduttore](https://github.com/LoreXaI/Revival-OS/blob/993079e/tools/raid1-opt-01/profiles.py) usa come capacità di servizio l’avanzamento isolato misurato, arrotondato per difetto al KiB/s. Conserva separati profili, scenari e [sorgenti SIM-08](https://github.com/LoreXaI/Revival-OS/tree/295f13f/tools/kirkwood-sim/sim08). A velocità effettiva di 32 MiB/s e costo per MiB costante il margine teorico rispetto a REF sarebbe 43,46 punti di core per C4 e 48,07 per LDMIA. A saturazione il margine si è invece tradotto in altro lavoro RAID.

Per un limite di 32 MiB/s, il modello da 8.191 blocchi produce i seguenti massimi di completamenti logici in 100 ms. Ogni cella indica KiB con quattro e con 31 posti di coda. Sono vincoli simulati distinti dalla soglia di contesa della 0009.

| Profilo di servizio | Nativo | Attesa di 100 ms | Riporto frazionario |
|---|---:|---:|---:|
| REF | 3.712 / 3.712 | 3.712 / 3.712 | 3.712 / 3.712 |
| C4 | 7.232 / 7.232 | 6.400 / 7.232 | 4.992 / 3.328 |
| LDMIA | 8.000 / 8.000 | 5.760 / 6.528 | 4.608 / 3.328 |

Nel modello a quattro posti su LDMIA si passa da 18 attese native a 94 con intervallo di 100 ms e 117 con riporto. Le attese consecutive senza nuove emissioni scendono da tre a zero in entrambi i casi. Il costo dei risvegli sul core resta da misurare. Nel modello separato ispirato a DRBD (128 MiB), quattro blocchi da 64 KiB ogni 10 ms limitano già a 25 MiB/s il regime stazionario. Si osservano circa 24,7–25,0 MiB/s anche senza retroazione. A 31 posti il controllo aperto e quello dinamico arrivano vicino a 32 MiB/s. I risultati a 8, 16, 24, 32 e limite di sistema sono nell’allegato. Nessun adattamento dei replay originali o inferenza di latenza SMB da queste simulazioni.

**Decisione.** Approfondire LDMIA senza promozione. C4 resta il riferimento portabile. Le prove miste di entrambe le varianti sono state interrotte prima dei dati. Mancano confronto a pari dose e velocità sul NAS, ordine inverso, conferma del vantaggio applicativo e costo interno su DIAG. Le successive verifiche su regolatore, riuso, scritture e secondo lettore restano separate dal confronto delle pagine.

[LDMIA.json](evidence/raid1-opt-01/v15/LDMIA.json) · [LDMIA-io.json](evidence/raid1-opt-01/v15/LDMIA-io.json) · [regions.json](evidence/raid1-opt-01/v15/regions.json) · [profiles.json](evidence/raid1-opt-01/v15/profiles.json) · [manifest.json](evidence/raid1-opt-01/v15/manifest.json) · [SHA256SUMS.txt](evidence/raid1-opt-01/v15/SHA256SUMS.txt)

## Perché mancano le misure simultanee delle varianti?

Il GET integro della 96 resta un riferimento descrittivo. Con C4 e LDMIA i tentativi mixed-02 si sono fermati prima dell’apertura del servizio di prova. Il [riduttore delle esclusioni](https://github.com/LoreXaI/Revival-OS/blob/58fe6f5/tools/raid1-opt-01/mixed_veto.py) verifica i due archivi, la corrispondenza fra eventi lato NAS e lato PC, l’assenza di READY e il rientro separato dei due casi.

- **C4.** L’avvio ha restituito `start lock` dopo 437 ms dal GO. Sul primario il controllo usa i descrittori 8 e 9 per pianificatore e avvio RAID. Il segnale comprende anche tipo, proprietà e identità del file aperto. Non dimostra contesa. Il custode è uscito senza conferma del ritiro. B ha verificato la chiusura separatamente.
- **LDMIA.** Il custode ha segnalato `settling identity` 37,541 s dopo ACK. Il controllo precede calendario e protezione termica nel giro fallito. Comprende identità di avvio, topologia, mount, errori, mismatch, limiti e scrivibilità del volume. L’annullamento è confermato. I due campioni a riposo seguenti sono regolari. Nessun dato permette di scegliere quale predicato fosse falso nell’istante del veto.

La diagnostica passiva di laboratorio successiva annota il predicato prima delle letture. Nei 16 casi su host e nei 16 su BusyBox ARM926 emulata ha conservato decisioni e numero di controlli, senza nuovo tentativo. Per esempio, un transitorio `write-pending` è distinguibile nella prova sintetica. Attribuirlo al NAS sarebbe arbitrario. Le verifiche non sono entrate nelle immagini.

**Ordine operativo per una futura ripresa.** Prima di lasciare una variante con una prova mista incompleta, chiudere il rientro del carico, esaminare la causa e stabilire se sia correggibile sullo stesso avvio. In questa sessione il ripristino era già in corso alla richiesta di riprova. La riprova è stata annullata. Non sono stati aggiunti riavvii.

Il prototipo separato per i lock distingue file, apertura, inode, contesa ed errore sul singolo descrittore. La modalità predefinita fa un tentativo. In laboratorio è stata esaminata anche una variante che ripete la sola acquisizione per contesa esplicita, senza ripetere il comando di avvio. Sono stati verificati 24 casi con BusyBox ARM emulata. Nessuna delle due modalità ha partecipato alle misure pubblicate.

## È stato verificato il ritorno alla 96?

**Sì.** L’aggiornamento firmato LDMIA → REF ha chiuso la sequenza REF → C4 → LDMIA → REF. In ciascun avvio si è confrontata l’impronta della partizione p1 insieme alla nota del modulo effettivamente caricato. L’ultimo avvio restituisce p1 `b4a5403a`, RAID1 `adc0974d` e md-mod `e2596268`. Kernel, FDT e GPT sono invariati, p2 è montata. Nessuna riscrittura NOR o sostituzione a caldo. L’avvio di prova è passato a installed, con protezione storage normale, GE0 a 1 Gbit/s, GE1 senza portante, Samba e web presenti, Media e rTorrent attivi e aMule fermo. Nessuna modifica alle politiche di avvio. Il processo desktop ha ripreso l’esecuzione, è rimasto solo l’automount sul PC e B ha verificato l’assenza di entrambe le credenziali temporanee.

La sostituzione modulare su p1 firmata è percorribile per questa specifica composizione. Presuppone codice assente dal caricamento anticipato, compatibilità dei simboli e degli indici, prova del modulo in uso, pacchetto di ritorno verificato e gestione dei servizi che richiedono un ripristino esplicito. Non trasferire automaticamente la procedura ai driver necessari prima del cambio di root.

[LDMIA-REF.json](evidence/raid1-opt-01/v16/LDMIA-REF.json) · [veto.json](evidence/raid1-opt-01/v16/veto.json) · [manifest.json](evidence/raid1-opt-01/v16/manifest.json) · [SHA256SUMS.txt](evidence/raid1-opt-01/v16/SHA256SUMS.txt)

## Come si decide sul Kirkwood?

Il protocollo iniziale sulla 96 originale richiede due ammissioni di quiete a distanza di almeno 300 s, temperature fresche, custodia autonoma del solo check dedicato e prova di avanzamento. Il primo confronto usa un GET Direct120 cifrato di 49 MiB da RAM, QD1, READ da 1 MiB. I GET isolati della sequenza 1/8/8/1 hanno dato a 1 MiB 12,35 e 10,72 MiB/s, massimi di 101,56 e 299,08 ms, zero e 260 ritrasmissioni. La previsione congiunta richiede **SMB sotto 10,72 e MD sotto 34,958 MiB/s durante i dati**. Intervalli che includono l’allestimento del listener non bastano. Conservare tempi del primo dato, pause interne, progressi dei membri, IRQ, arresto e drenaggio. Su 49 consegne il p99 per rango superiore coincide col massimo.

Riprendere i picchi di SIM-07 alle READ 7, 15, 23, 31, 39, 47 e 10, 18, 26, 34, 42. Controllare i massimi locali sopra 150 e 200 ms con intervalli da 0,90 a 1,10 s. A 1 MiB otto richieste e 8 MiB coincidono. Servono variazione della geometria e della fase e cronologia del regolatore per attribuire una causa. Mantenere separati recuperi TCP e pause senza ritrasmissioni.

**Decisione attuale.** Conservare REF. LDMIA merita la controprova per il vantaggio osservato, C4 resta la finalista portabile. Per decidere confrontare pari settori sullo stesso tratto, pari velocità effettiva entro il 5% e profilo libero a regime per almeno 40 s. Ripetere a ordine inverso e con ritorno REF prima della selezione. Verificare anche i servizi ordinari. Cercare almeno il 5% di risparmio globale in entrambi gli ordini e nessuna regressione ripetuta del servizio oltre la dispersione dei controlli. Per preferire LDMIA occorrono altri due punti di risparmio sul costo REF, superiori anche a dispersione e incertezza. Qualunque errore di integrità o di rientro esclude la promozione.

### Quanto dipende dal regolatore?

Le 30 proiezioni di [MEM-04C](https://github.com/LoreXaI/Revival-OS/blob/295f13f/wiki/docs/testing/mem04c-phy.md) sono conservate. Con il 10% di risparmio netto si libererebbero 8,89 punti di core a 32 MiB/s e il tetto solo CPU diventerebbe 39,98 MiB/s. In 72 scenari di sensibilità SIM-08, profondità quattro, il profilo nativo senza limite esplicito con dischi da 28 MiB/s resta a 27,99 anche passando da zero a 25% di risparmio. Con capacità storage di 96 MiB/s sale da 35,98 a 47,97. Con limite 32 le attese passano da 4 a 10 in quest’ultimo scenario.

Il costo del confronto nel kernel fisico, l’effetto netto sul servizio e il nuovo limite restano aperti. Ricalibrare soltanto dopo le misure globali, con profili REF, C4 e LDMIA distinti e controlli indipendenti. Riesaminare poi i regolatori nativo, a 100 ms, frazionario e adattivo, le barriere, gli arretrati, le scritture e il secondo lettore. Riservare a SCHED-01 la contesa residua.

## Come ripetere la verifica?

[Codice e prerequisiti](https://github.com/LoreXaI/Revival-OS/tree/3d35668/tools/raid1-opt-01) · [Avvii, tentativi esclusi e riproduzione](https://github.com/LoreXaI/Revival-OS/blob/3d35668/tools/raid1-opt-01/guest/README.md) · [Previsioni di C](https://github.com/LoreXaI/Revival-OS/blob/05935c9/tools/raid1-opt-01/guest/FORECAST.md).

Il manifesto riporta i comandi e gli identificativi delle sorgenti. La riduzione indipendente dei 32 intervalli e la decodifica RC01 si ripetono dagli estratti. Le prove complete richiedono anche gli ingressi privati di laboratorio. Le console restano nel deposito con le ricevute di avvio. Il messaggio `check done` può precedere lo svuotamento delle richieste. Controllare anche il ritorno a idle e il contatore finale.

* **Provenienza** · [manifest.json](evidence/raid1-opt-01/v1/manifest.json) · [SHA256SUMS.txt](evidence/raid1-opt-01/v1/SHA256SUMS.txt)
* **Build e ritorno** · [modules.json](evidence/raid1-opt-01/v1/modules.json) · [abi.json](evidence/raid1-opt-01/v1/abi.json) · [semantic.json](evidence/raid1-opt-01/v1/semantic.json) · [usb.json](evidence/raid1-opt-01/v1/usb.json) · [diag.json](evidence/raid1-opt-01/v1/diag.json)
* **ARM926 e sensibilità** · [orders.json](evidence/raid1-opt-01/v1/orders.json) · [guest.json](evidence/raid1-opt-01/v1/guest.json) · [sensitivity.json](evidence/raid1-opt-01/v1/sensitivity.json) · [sim.json](evidence/raid1-opt-01/v1/sim.json)
* **RC01, confronto e parentesi vuota** · [rc01-1.hex.txt](evidence/raid1-opt-01/v1/rc01-1.hex.txt) · [rc01-1.json](evidence/raid1-opt-01/v1/rc01-1.json) · [rc01-2.hex.txt](evidence/raid1-opt-01/v1/rc01-2.hex.txt) · [rc01-2.json](evidence/raid1-opt-01/v1/rc01-2.json)
