# OPT-02-PHY · Dove conviene anticipare le letture?

**Candidata 1.91, Linux 6.12.119.** Confronto NFS in RAM concluso con due worker e pipe originale. N256 selezionata per la candidata, N512 conservata per i flussi lunghi. Previsioni su b91e2f8 e laboratorio ba616bf. Valutare a parte l'anticipo di md0. A 256 KiB il guest dimezza quasi le operazioni dei membri sui flussi lunghi, ma in alcune interruzioni legge molto più del necessario. L’integrazione e la verifica dell’immagine di servizio competono ad A e B.

[Indice](index.md) · [OPT-02 e primo confronto NFS lungo](opt02.md) · [HW-TX-01](hw-tx-01.md) · [Kit e previsioni](https://github.com/LoreXaI/Revival-OS/tree/eae04971c89307a01b80a892004079ae797d9bd2/tools/kirkwood-sim/opt02phy)

Il [controllo passivo di B](evidence/opt02phy/v1/preflight.json) riporta 65.536 B, due thread NFSD e anticipo 128 KiB sul volume. Il guest inizia a 32 KiB di NFSD. Le simulazioni HTTP e NFS usano ARM926 con 256 MiB, due endpoint TCP sullo stesso core, ext4 RAID1 metadata 1.0, LDMIA-U e dischi virtuali. I tempi includono il client. Il controllo fisico RA-02 copre il 7042. NFS-04 usa il Feroceon con un export in RAM. Restano separati i descrittori EDMA e il MAC reale.

## Quale limite NFS conviene sul Feroceon?

**A ha selezionato N256 con anticipo MD invariato a 128 KiB per la candidata.** Il [lotto fisico NFS-04](https://github.com/LoreXaI/Revival-OS/tree/9b26a3348e6188a10e50f35fa5820e375d6f7bf5/wiki/docs/testing/evidence/opt-02-phy/v6) misura un export temporaneo isolato e sei mount nuovi con due worker e pipe originale. I controlli confermano readback, drenaggio e ritorno a 64 KiB. I dati non misurano il 7042, la durabilità su disco o la concorrenza. I turni esclusi rimangono separati.

| NFSD KiB | READ per MiB | WRITE + COMMIT | READ 32 MiB in MiB/s | Primo MiB in ms | Massimo dei 31 intervalli successivi in ms |
|---|---:|---:|---:|---:|---:|
| 64 | 16 | 17 + 1 | 103,68 / 96,97 | 10,67 / 10,84 | 11,36 / 28,85 |
| 256 | 4 | 5 + 1 | 110,99 / 108,85 | 11,99 / 12,69 | 9,01 / 11,35 |
| 512 | 2 | 3 + 1 | 110,80 / 110,77 | 15,95 / 15,93 | 9,12 / 9,04 |

Ordine 64–256–512–512–256–64, per riga andata e ritorno. Contenuto verificato, nessun invio RPC supplementare nei trasferimenti. WRITE da 1 MiB + 37 B con fsync conclusa. Rsize e wsize negoziati corrispondono ai tetti. Le [previsioni congelate 1 e 2](https://github.com/LoreXaI/Revival-OS/blob/eae04971c89307a01b80a892004079ae797d9bd2/tools/kirkwood-sim/opt02phy/FORECAST.md) trovano riscontro per la geometria. **Il risparmio CPU resta indeterminato.** I bordi NAS comprendono più fasi, da 156 a 256 tick occupati, contro letture di circa 0,29–0,33 s. La variazione non si può assegnare alle sole READ.

N256 supera N64 del 7,05% e 12,25%. Anche il riferimento varia del −6,47% fra gli estremi. N512 rispetto a N256 paga 3,97/3,24 ms sul primo MiB e recupera 3,48/8,34 ms sui 31 successivi. Il saldo su 32 MiB è +0,48/−5,10 ms di durata, −0,17/+1,77% di banda. Il massimo iniziale di N512 è distinto dalle pause successive. Il margine sui flussi più lunghi richiede una misura dedicata prima di preferire N512. Questi due ordini sullo stesso avvio non forniscono una stima della variabilità fra avvii.

Il [replay indipendente](https://github.com/LoreXaI/Revival-OS/blob/b6d1557d6629d5b8e056c1ad5549830001904257/tools/kirkwood-sim/opt02phy/nfs04.py) rilegge direttamente le consegne cumulative, i conteggi RPC e i bordi CPU. Da `tools/kirkwood-sim/opt02phy` eseguire `python3 -B nfs04.py /percorso/v6` sulla directory pubblicata dalla candidata e confrontare con [il profilo ridotto](evidence/opt02phy/v2/nfs04.json). Le impronte verificano i due ingressi. Gli scarti confrontano coppie nello stesso ordine. Il p95 riguarda i 31 intervalli successivi alla prima consegna. [Manifesto](evidence/opt02phy/v2/manifest.json) e [impronte](evidence/opt02phy/v2/SHA256SUMS.txt). Il simulatore conserva la prima consegna distinta dal ritmo successivo senza ricalibrare i costi kernel.

## Quale previsione conferma il 7042?

**RA-02 conferma la parte storage della previsione 3.** Nella [prova pubblica della candidata](https://github.com/LoreXaI/Revival-OS/blob/57533379af53fffea9ebde1de5a56ec5072d38af/wiki/docs/testing/opt-02-phy.md) un lettore locale verifica sei volte 128 MiB a cache fredda. Nell'ordine 128/128/128/256/256/128 KiB le letture per MiB sono 8/8/8/4/4/8 su md0 e altrettante sul membro attivo, senza sommarle. Sempre 262.144 settori per livello e zero fusioni in lettura. Il calo del 50% supera il quarto previsto come riscontro forte, a parità di settori. Anche gli IRQ del 7042 passano da 8 a 4 per MiB nelle coppie pulite. Il secondo controllo presenta 1.032 IRQ anziché 1.024 e comprende tre scritture MD. Nessuna attribuzione fissa di un IRQ per richiesta.

La geometria passa dal guest al dispositivo. La banda locale dei quattro controlli a 128 KiB varia da 52,51 a 86,03 MiB/s. Nella [controprova ARM926](https://github.com/LoreXaI/Revival-OS/tree/57533379af53fffea9ebde1de5a56ec5072d38af/wiki/docs/testing/evidence/opt-02-phy/v4) due lettori da 256 KiB in regioni separate fanno salire l'anticipo inutilizzato da 320 a 832 KiB. Mantenere 128 KiB globale e valutare separatamente il sequenziale lungo. La prova locale lascia aperto il confronto NFS con N256 e N512.

Per riprodurre il [controllo](https://github.com/LoreXaI/Revival-OS/blob/fc78ea765cb28ac584d64daa82681455e0a904d7/tools/kirkwood-sim/opt02phy/ra02.py) da `tools/kirkwood-sim/opt02phy` eseguire `python3 -B ra02.py`. Richiede l'oggetto Git 5753337 locale oppure come argomento la cartella pubblica `opt-02-phy` con `v3/feroceon.json` e `v4/summary.json` della stessa revisione. Il controllo verifica i due SHA-256 prima del calcolo. Ingressi originali nella candidata, previsioni conservate.

## Cosa passa ai dischi?

File da 264 MiB, più grande della RAM emulata. Due passaggi in ordine inverso AC, DB, BD, CA senza contatori interni. Ogni riga riporta la media dei due GET da 264 MiB per variante. Lighttpd 1.4.81 usa il binario p1 in un listener di laboratorio. Per ReadyMedia 1.3.3 è stato estratto il percorso originale di invio con un server di prova, senza database, scanner e negoziazione DLNA.

| Caso | Pipe e RA md0 in KiB | Letture membri Lighttpd / media | IRQ 67 Lighttpd / media | CPU ms/MiB Lighttpd / media | MiB/s Lighttpd / media |
|---|---|---:|---:|---:|---:|
| A | 64 e 128 | 2118,5 / 2114 | 2135,5 / 2129,5 | 12,37 / 11,25 | 80,89 / 88,93 |
| B | 256 e 128 | 1062 / 1068,5 | 1084,5 / 1089 | 11,02 / 9,92 | 91,01 / 101,03 |
| C | 64 e 256 | 1075 / 1074 | 1088,5 / 1083 | 11,10 / 10,19 | 90,19 / 98,35 |
| D | 256 e 256 | 1068,5 / 1065,5 | 1088,5 / 1082,5 | 10,76 / 9,85 | 92,87 / 101,69 |

A parità di lettore i settori sono invariati, 540.684 e 540.682 rispettivamente. IRQ 67 include le attività della fixture su sym53c8xx. Il solo anticipo recupera quasi tutta l'aggregazione. B resta interessante per il servizio media. La previsione di scarso margine ulteriore in D regge per le letture dei membri virtuali. Resta un vantaggio di D su C nella CPU media, con due sole repliche. Il confronto B/C deve includere anche l'estensione globale a tutti i lettori del volume che comporta C.

## Le consegne seguono la produzione?

Due avvii diagnostici distinti. Sul binario Lighttpd le intestazioni osservate da 254–255 B lasciano invii centrali disallineati, come i 253 B storici. 1.057 chiamate dirette. La pipe da 256 KiB riduce i riempimenti da 5.280 a 2.112, lasciando 5.280 invii interni e 4.223 MSG_MORE. Sulla coppia ricompilata HTTP-ALIGN porta i riempimenti a 4.225 con la pipe originale e 1.057 con la maggiore. Gli invii diventano 4.225. Banda e CPU oscillano rispetto alla build appaiata. Conservare la modifica in laboratorio.

Nel percorso media una singola sendfile accetta 276.824.064 B. I passaggi scendono da 4.224 a 1.056, con 4.224 invii e 4.223 MSG_MORE. Nessun fallback osservato, compresi i Range. Con l'interruzione si osservano anche ritorni corti ed EPIPE. Dividere soltanto la richiesta iniziale a 4 MiB manterrebbe 4.224 passaggi su A. Una futura controprova selettiva di MC-13 potrebbe dare POSIX_FADV_SEQUENTIAL sul solo file di un video lungo dopo il primo invio pieno. Tenere un controllo identico senza consiglio, escludere Range anche ignorati, seek e ritmi speciali. Stima condizionata alla finestra iniziale di 128 KiB. Nessuna modifica applicata.

## Cosa costa interrompere?

- Sui Range freddi da 8 MiB + 253 B, A legge 16.788 settori, C 17.300, 256 KiB aggiuntivi. La ripetizione calda legge zero in entrambi i servizi. A parità di anticipo, l'allineamento e la geometria della pipe possono cambiare il lavoro.
- Con due Range da 32 MiB sovrapposti, il secondo lettore Lighttpd migliora la banda in C ma il p95 per passo di 128 KiB passa da 6,77/8,47 a 8,86/11,14 ms. Per media scende da 11,43/10,30 a 8,34/9,31 ms. Contatori condivisi, attese e controllo dei dati inclusi.
- Interruzione media dopo 64 KiB verificati, chiusura e attesa di 100 ms senza attestazione di drenaggio. A legge 2.048/768 settori e il socket ha accettato 768/128 KiB. C legge 4.864/4.864 settori e il socket ha accettato 1.888/1.920 KiB. Il segno si inverte con la pipe maggiore. B totalizza 5.120 settori e 1.920 KiB accettati, D 1.536 e 256 KiB in ciascun ordine. Sono quantità accettate localmente. Il consumo remoto effettivo oltre il prefisso è ignoto.
- Negli avvii con sonde, sommando otto interruzioni per geometria, il 79,5% e 66,3% dei byte in eccesso sui membri è già accettato dal socket oltre il prefisso. Il residuo include dati passati in pipe, anticipo e metadati. Il solo readahead non determina lo spreco.

**Effetto della verifica.** Nei 16 flussi diagnostici i 528 intervalli più lunghi presi a gruppi di 33 per flusso coincidono tutti con il controllo ogni 8 MiB. Anche con LDMIA sul client e sonde disattivate 1.005 verifiche su 1.056 superano tutti gli intervalli privi di verifica del rispettivo flusso. Il primo intervallo comprende la lettura dell'header un byte per chiamata. Le pause e RetransSegs del loopback non consentono attribuzioni alla rete fisica. Il replay calcola limiti sui quantili a traccia fissa. Nessuna sottrazione di CPU dalla durata per stimare banda.

## Quando il lettore compete davvero con lo scrittore?

Prima serie, fsync finale. Su 12 coppie con processi concorrenti il contatore WRITE di NFSD resta fermo fino all'ultima lettura. Il peggioramento del p95 per N512 a RA256 non è attribuibile a WRITE più grandi già trattate dal server. Con passi di lettura da 64 KiB, N256 e N512 richiedono entrambi 64 READ per 8 MiB. La dose WRITE allineata passa da 32 a 16 RPC. Il client vincolato a 64 KiB ne richiede 128. Controllate anche scritture corte e prefisso a zero.

Seconda serie, partenza sincronizzata e fsync ogni MiB. In tutte le 14 coppie si osserva progresso WRITE e COMMIT fra campioni interamente interni al lettore. A RA128 N512 accorcia la coppia da 557,28/545,29 a 550,40/536,63 ms e il p95 da 8,79/10,42 a 6,42/9,15 ms. Il lettore termina però 0,30/11,65 ms più tardi. Il risparmio di uno o due tick è incerto. A RA256 la durata cambia di −13,06 e +17,11 ms. Nessun vantaggio robusto limitando separatamente rsize o wsize. A due worker N512 richiede fino a 512 KiB teorici in più di N256 per le pagine RPC.

**Export RAM isolato.** In un guest distinto l'antenato 0700 lascia funzionare mountd, con tmpfs autonomo 0550, limite di 48 MiB e 16 inode, nosuid,nodev,noexec, fsid esplicito, mountpoint, sync, secure, all_squash e root_squash. Con N64/N256/N512 una lettura da 32 MiB + 137 B richiede 513/129/65 READ. Scrittura su file preesistente da 2 MiB + 137 B in 33/9/5 WRITE, un COMMIT per dose. La CREATE di controllo fallisce come previsto. Rilettura, controllo lato server e ritorno al massimo iniziale 32 KiB anche dopo rifiuto a servizio attivo. La RAM verifica la procedura e l'integrità dei byte, senza prova di persistenza ai guasti. Per la produzione restano obbligatori i controlli di B e il ripristino del valore effettivo.

## Come riprodurre le verifiche?

Dal [kit](https://github.com/LoreXaI/Revival-OS/tree/eae04971c89307a01b80a892004079ae797d9bd2/tools/kirkwood-sim/opt02phy) eseguire `bash check.sh` senza rete. Le prove dAC e ram1 escluse sono identificate nella procedura. Le dosi di controllo sono separate dalle misure sul NAS. Per ASYM-01 conservare le ipotesi e i limiti in [HW-TX-01](hw-tx-01.md).

- [Estratto HTTP](evidence/opt02phy/v1/http.json) · [Risultati](evidence/opt02phy/v1/http-results.json) · [Confronti](evidence/opt02phy/v1/contrast.json) · [Controllo delle pause](evidence/opt02phy/v1/observer.json)
- [Fsync finale](evidence/opt02phy/v1/prior.json) · [Fsync ogni MiB](evidence/opt02phy/v1/overlap.json) · [RAM](evidence/opt02phy/v1/ram.json)
- [Decodifiche TX](evidence/opt02phy/v1/layout.json) · [Mappatura delle code](evidence/opt02phy/v1/qmap.json) · [Manifesto](evidence/opt02phy/v1/manifest.json) · [Impronte](evidence/opt02phy/v1/SHA256SUMS.txt)
