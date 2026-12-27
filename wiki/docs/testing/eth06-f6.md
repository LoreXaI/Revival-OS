# ETH-06 F6 · Quali modifiche meritano la qualifica?

[Esito applicativo del lotto 95 e registro dei 38 obiettivi](#quali-patch-superano-il-confronto-applicativo)

[Piano originale dei quattro profili su 91 R4](#quali-confronti-richiedono-ancora-la-91-r4)

[Riarmo NAPI simultaneo a 100/100](#il-riarmo-condizionale-e-stato-esercitato-su-entrambe-le-porte)

[Cache SKB e confronti fra le due porte](#cosa-cambia-nella-cache-sul-kirkwood)

[Validazione indipendente del modello IRQ e NAPI](#quanto-migliora-la-previsione-di-irq-e-poll)

[Limite READ nei servizi P4 in ARM926](#come-cambia-il-limite-read-nei-servizi-p4)

[Avvio di 91 R4 e perimetro del turno 94](#quale-configurazione-ha-raggiunto-il-banco)

[Buchi TCP e cinque configurazioni SMB su P4](#dove-cadono-i-buchi-tcp-su-p4)

[Consegne SMB, ritrasmissioni e QK-TCP nelle due direzioni](#le-pause-smb-richiedono-ritrasmissioni)

**Selezione statica 89 confermata.** [Riduzione appaiata e READ su P4](#come-confrontare-i-costi-senza-cambiare-la-sonda) · [Diagnostica 91 e timer Orion](#quanto-costa-osservare-la-cache-napi) · [Cache, prezzi e verifiche dinamiche](#r1-e-riciclo-tx-richiedono-una-scelta-adattiva) · [Ablazione e decisioni](#quali-patch-resistono-alla-prova-di-ablazione) · [Turno fisico proposto](#quali-prove-possono-cambiare-la-decisione). Nessuna promozione.

[Collaudi](index.md) · [Registro dei 38 obiettivi](eth06-coverage.md) · [Dossier e allegati](eth06.md#quali-patch-meritano-la-qualifica-f6) · [MEM-03](mem03-close.md)

Studio sul ramo sperimentale Kirkwood Simulator, candidata 1.91 r5 e Linux 6.12.119. Ai quattro GET fisici del lotto 92 su H3/P4 seguono cinque confronti applicativi e tre GET diagnostici. Il confronto fra NIC del lotto 93 avviene nel guest. La validazione F5 del turno 85 conserva intatti i suoi 14 esiti ammessi su 17, le esclusioni e le previsioni originali. Le revisioni fino a 88 escludevano la sessione dalla taratura. La revisione 89 ne riusa un derivato per lo sviluppo. Il turno 94 ha un nuovo avvio. La verifica indipendente usa soltanto le osservazioni riservate a questo scopo.

Per ridurre le copie valutare [i lotti di S1 Direct](#quale-lotto-interno-conviene-a-s1-direct) separatamente dalla READ. Resta aperto il [caso Windows da 4 GB](#come-verificare-gli-arresti-della-copia-windows-da-4-gb).

Per il confronto fra protocolli, vedere [percorsi Linux e syscall osservate](#quali-servizi-evitano-il-passaggio-del-file-in-spazio-utente) e [condizioni da confrontare](#quali-confronti-portare-al-banco).

## Come cambia il limite READ nei servizi P4?

**In ARM926 la modifica di una riga ha portato il limite READ da 8 a 1 MiB e il ripristino lo ha riportato a 8 MiB in tutti gli otto confronti.** WRITE e transazioni sono rimaste a 8 MiB. Le quattro configurazioni hanno superato la prova sia con il volume in lettura e scrittura sia in sola lettura.

| Configurazione del servizio | GET con verifica SHA-256 | PUT con confronto dei byte | PUT negati verificati |
| --- | ---: | ---: | ---: |
| Predefinita | 6 | 3 | — |
| Gruppi e condivisione Work | 6 | 3 | — |
| Gruppi e impostazioni con preferenza GCM | 6 | 3 | — |
| Impostazioni senza gruppi, sottodirectory Legacy e preferenza CCM | 6 | 3 | 3 |

I trattini indicano controlli negativi non eseguiti. In Legacy i tre tentativi in sola lettura hanno restituito `NT_STATUS_ACCESS_DENIED` senza lasciare file.

### Che cosa ha verificato il guest?

Il guest Linux 6.12.119 usa una root derivata da P4, una 8139cp virtuale e dati sintetici. Il client sul PC raggiunge Samba attraverso la rete isolata di QEMU. Il [limite sperimentale](evidence/eth06/turn84-v1/read-1024.patch) è applicato al modello di configurazione con un mount temporaneo. A ogni passaggio il servizio rigenera la configurazione. Il confronto con `testparm` ha isolato il cambiamento della READ, con 8.192 crediti massimi. Al ritorno coincidono configurazione generata e valori effettivi. Le impronte delle due root sono rimaste invariate rispetto ai rispettivi ingressi.

Una connessione separata verifica SMB 3.1.1, firma obbligatoria, supporto alla cifratura e ai crediti multipli. `smbclient` richiede la cifratura e trasferisce un file di 1.048.591 B, appena oltre il limite di 1 MiB. Le preferenze di configurazione da sole non identificano il cifrario usato. I limiti negoziati non misurano la profondità delle richieste.

I [tentativi](evidence/eth06/app-94-v1/attempts.json) includono due esclusioni prima della prima riga valida. Nel primo il client ha segnalato un errore. Nel terzo è uscito con codice zero, ma mancava il file locale. Per le prove successive è stata riallineata la proprietà dei dati sintetici al profilo del servizio, compreso il file sotto Legacy. Resta indeterminata la causa esatta dei due esiti.

Per la decisione sui servizi ordinari restano da verificare prestazioni in lettura e scrittura, interferenza sugli altri servizi e continuità con i client reali. I [GET fisici da 49 MiB](#quale-configurazione-ha-raggiunto-il-banco) usano un listener dedicato. La copia Windows da 4 GB e il veto SD1 nella copia Linux da 4.097 MiB restano aperti e distinti. Nessuna modifica alla candidata.

[cases.json](evidence/eth06/app-94-v1/cases.json) · [attempts.json](evidence/eth06/app-94-v1/attempts.json) · [manifest.json](evidence/eth06/app-94-v1/manifest.json) · [SHA256SUMS.txt](evidence/eth06/app-94-v1/SHA256SUMS.txt)

## Cosa cambia nella cache sul Kirkwood?

**48 delle 52 finestre di caratterizzazione sono ammesse.** La validazione indipendente era già chiusa e resta separata. Il [registro](evidence/eth06/char-94-v1/receipts.json) lega le letture a otto manifesti per 2.095 artefatti. Le 27 prove di costo ammesse includono due riferimenti a sonda spenta. Passano tutti gli 11 doppi e gli 8 singoli a sonde spente e 2 dei 4 riscontri dei percorsi con T0. Ogni posizione ha esposto traffico una sola volta. Mancano un riscontro indipendente del riscaldamento dei ring e la misura della saturazione con le modifiche.

**Sul profilo 001/010 la domanda del refill spiega meglio i rifornimenti RX della semplice cache vuota.** Nelle sette finestre a soli contatori su GE0 TX e GE1 RX, 16 MiB per flusso a 2 MiB/s, il confronto fra disponibilità e domanda iniziali ha individuato tutti i 141 giri con rifornimento. La cache era già vuota in 31 di questi giri. La prova misura un evento interno, senza stabilire il vantaggio di una politica adattiva.

| Segnale prima del giro | Giri considerati | Eventi anticipati | Falsi positivi | Eventi mancati |
| --- | ---: | ---: | ---: | ---: |
| RX, cache vuota | 8.913 | 31 | 27 | 110 |
| RX, disponibilità sotto la domanda R1 | 8.487 | 141 | 0 | 0 |
| TX, almeno 48 teste in cache | 14.238 | 20 | 627 | 0 |

La seconda riga considera solo i giri con domanda R1 positiva. La domanda è il minimo fra credito residuo, 16 descrittori e buchi del ring di quella coda. Sul lato TX una scorta elevata segnala molti più giri dei 20 in cui la cache scarica teste. Una chiamata a `napi_consume_skb` può incontrare uno SKB fclone e uscire prima del deposito. I contatori fra porte non identificano la singola struttura riutilizzata. La pagina dati e la testa SKB seguono contabilità distinte.

Nelle stesse sette finestre GE0 ha chiamato 5.352 volte il percorso di riciclo. Il core ha registrato 837 depositi effettivi (15,64%) e 4.515 esclusioni fclone (84,36%). In GE1 si osservano 82.496 prelievi, 141 rifornimenti da 16 teste e 4.853 passaggi a una pagina dati diversa. La differenza fra depositi e prelievi indica quanto contino i percorsi esterni ai due punti osservati. Attribuire ciascun prelievo RX al riciclo TX di GE0 sarebbe errato.

Con R1 su GE1 e percorso originale su GE0, le posizioni 20, 22 e 24 forniscono un controllo a pari domanda per flusso. Il rapporto fra domanda e disponibilità individua 46 rifornimenti su 3.286 giri idonei, senza errori di classificazione. Con la sola cache vuota ne individua 6. Per 10.000 prelievi risultano 13,01 rifornimenti con GE0 originale e 17,09 con riciclo TX su GE0. Le serie hanno lunghezza e collocazione temporale diverse. In questa geometria manca un segnale di riduzione dei rifornimenti grazie al riciclo sull'altra porta.

### Quanto pesa la sonda?

Nelle posizioni 01–03 a profilo costante la CPU occupata durante il trasferimento visto da GE0 vale circa 21,5%, 22,5%, 25,4% a sonda spenta, soli contatori e di nuovo spenta. I due intervalli CPU dei processi NAS si sovrappongono. La quota è ricavata una volta dai tick globali ai bordi del socket GE0, escludendo idle e iowait. La variazione fra i riferimenti supera la differenza con la sonda accesa. La terna non isola il costo residuo della diagnostica.

Nella 07 i due flussi hanno raggiunto DONE ma è scaduto il termine prima della chiusura. Le pagine della generazione 5 sono state recuperate sotto custodia alla 08 soltanto per ricostruire il registro. Il modo 5, coppie di letture di sched_clock, resta escluso. Dalla 08 il termine di 18 secondi si applica fino ai DONE di tutti gli estremi. La sola chiusura ha al massimo 12 secondi aggiuntivi, rispettando le scadenze dei custodi e la riserva per i campioni successivi.

Il controllo di frequenza diretto manca e la vista nominale richiedeva 54 pagine ammesse. Il [replay parziale](https://github.com/LoreXaI/Revival-OS/blob/4b5cbdb260e37e2f1a6327528d9858c82a9fa93d/tools/kirkwood-sim/qk01/eth06/f6_partial94.py) conserva le letture native senza attribuire un prezzo in ns alle operazioni. Nella 05 le coppie Timer 0 distano in media 27,59 tick in TX e 27,34 in RX. Nella 09 le coppie ktime_get_ns distano rispettivamente 329,86 e 311,63 ns. Sono orologi diversi. Le durate includono gli interrupt e la sottrazione di una coppia a vuoto non garantisce il trasferimento del costo al punto strumentato.

La posizione 28, riferimento 000/000 del modo 2, ha completato il traffico. Il settimo controllo di salute, avviato 4,229 s dopo l'ultimo COMPLETE, ha dato un veto aggregato su protezioni, manutenzione o termica. Il controllo finale è passato, ma non identifica quale condizione fosse vera al settimo campione. Manca quindi il riferimento temporale senza modifiche. Restano due confronti a parità di selettore remoto.

| Leva, porta | Posizioni | Classe | Turni campionati | Operazioni |
| --- | --- | --- | ---: | ---: |
| R1 GE1, riciclo attivo su GE0 | 18 → 11 | ordinaria | 14 → 19 | 53 → 75 |
| R1 GE1, riciclo attivo su GE0 | 18 → 11 | speciale | 23 → 21 | 346 → 308 |
| Riciclo GE0, R1 attivo su GE1 | 23 → 11 | ordinaria | 65 → 66 | 23 → 27 |
| Riciclo GE0, R1 attivo su GE1 | 23 → 11 | speciale | 0 → 0 | 0 → 0 |

Il lavoro corrisponde a richieste di frammenti dati in RX e strutture SKB trattate in TX. Nessun confronto ha uguale numero di turni e uguale lavoro positivo. Manca anche la serie a profilo costante per distinguere intercetta e costo marginale. I coefficienti ipotizzati di −65 ns in RX e −45 ns in TX restano ipotesi.

### Quanto si ripete la firma di 376 byte?

Nelle 27 finestre ammesse fra le posizioni 01 e 29, il portatile ha spedito 432 MiB a GE1. Per ciascuna finestra il delta di byte ritrasmessi equivale a 376 volte il numero di ritrasmissioni. Si contano in tutto 148 ritrasmissioni su 318.100 segmenti dati in uscita, 55.648 byte, 148 duplicati segnalati via DSACK e nessun RTO. L'SRTT del portatile ai bordi finali va da 722 a 938 µs. Sul NAS il socket non segnala arrivi fuori ordine.

In ciascuna finestra il contatore TCPLossProbes del portatile coincide numericamente con le ritrasmissioni del socket. Il contatore globale TCPFastRetrans resta invariato. La concordanza sostiene l'ipotesi del blocco 189 anche su un secondo mittente. Il contatore delle sonde include tutto il namespace. Le somme non identificano la dimensione di ogni segmento né l'istante di armamento del timer. La traccia del Ryzen verso il guest resta l'evidenza diretta del meccanismo. Nessuna attribuzione alle 526 ritrasmissioni SMB nel verso opposto.

### Quale risultato si ripete cambiando porta?

Nelle posizioni 30–40 sono attive entrambe le porte. Il verso è quello del NAS. Ogni flusso trasferisce 16 MiB a 2 MiB/s con scritture da 64 KiB, MSS 1.448 e offload invariati. GE0 collega il PC, GE1 il portatile. Nella colonna CPU è riportato il tempo del **processo TCP sul NAS** per MiB. La quota globale è una misura distinta con i tick ai bordi del socket GE0 e comprende controllo, servizi e altri lavori del core.

| Posizione | GE0 / GE1 | Selettori | CPU GE0 / GE1 (ms/MiB) | CPU globale occupata | Ritrasmissioni dei mittenti GE0 / GE1 |
| ---: | --- | --- | ---: | ---: | ---: |
| 30 | RX/RX | 000/000 | 12,541 / 13,641 | 51,88% | 12 / 19 |
| 31 | RX/RX | 100/000 | 14,061 / 13,878 | 22,81% | 4 / 3 |
| 32 | RX/RX | 000/100 | 13,213 / 13,370 | 31,49% | 1 / 1 |
| 33 | TX/RX | 000/000 | 4,962 / 13,706 | 26,16% | 0 / 2 |
| 34 | TX/RX | 001/000 | 4,785 / 13,552 | 22,53% | 0 / 2 |
| 35 | TX/RX | 000/010 | 4,409 / 12,948 | 27,53% | 0 / 5 |
| 36 | TX/RX | 001/010 | 4,793 / 13,033 | 36,80% | 0 / 8 |
| 37 | RX/TX | 000/000 | 13,681 / 4,882 | 32,08% | 5 / 0 |
| 38 | RX/TX | 010/000 | 13,534 / 4,981 | 31,33% | 6 / 0 |
| 39 | RX/TX | 000/001 | 14,256 / 5,358 | 26,85% | 3 / 0 |
| 40 | RX/TX | 010/001 | 12,781 / 4,935 | 29,45% | 5 / 0 |

- **R1 RX.** Tenendo fisso il selettore TX, il tempo CPU del processo ricevente diminuisce del 5,53% e del 3,83% su GE1, dell'1,07% e del 10,34% su GE0. Le riduzioni corrispondono a 0,758, 0,519, 0,146 e 1,475 ms/MiB. Il segno è coerente sul processo. Il lavoro delle interruzioni e dei softirq non si ricava per differenza dal suo tempo CPU.
- **Riciclo TX.** A RX invariato, il costo del processo mittente varia di −3,55% e +8,71% su GE0, +9,75% e −0,93% su GE1. Il segno dipende dalla porta e dall'altro selettore. Il solo conteggio delle chiamate NAPI sovrastima i depositi.
- **Riarmo NAPI.** Nei due RX simultanei le ritrasmissioni totali scendono da 31 a 7 e 2. La quota CPU globale varia di decine di punti fra finestre. Con una sola osservazione per configurazione e in questo ordine, attribuire il calo alla patch sarebbe prematuro. Il criterio di correttezza riguarda la scrittura omessa dopo un completamento negato.

Per distinguere gli effetti combinati, si sottraggono al profilo con entrambe le modifiche i due profili singoli e si aggiunge il riferimento. La pausa è il massimo intervallo fra completamenti di blocchi TCP da 64 KiB sul destinatario. Questi valori descrivono l'interazione e dipendono anche dall'ordine delle finestre.

| GE0 / GE1 | CPU processo GE0 / GE1 (ms/MiB) | Pausa GE0 / GE1 (ms) |
| --- | ---: | ---: |
| TX/RX, 36 − 34 − 35 + 33 | +0,560 / +0,239 | +5,493 / +1,639 |
| RX/TX, 40 − 38 − 39 + 37 | −1,328 / −0,522 | +2,176 / −10,689 |

La differenza fra gli effetti di R1 con riciclo TX acceso e spento è +0,239 ms/MiB per il processo RX di GE1 e −1,328 per quello di GE0. I due versi coinvolgono client differenti. La disparità merita attenzione ma non identifica un passaggio di SKB fra porte. Il ritmo imposto impedisce di stimare un guadagno di capacità a domanda libera. Restano distinti i carichi SMB, il caso Windows e il blocco SD1 per la copia lunga.

### Quanto cambia il riferimento a porta singola?

Le posizioni 41–48 hanno profilo 000/000 e sonde spente. La dose da 32 MiB a 4 MiB/s pareggia la domanda complessiva dei due flussi. Quella da 16 MiB a 2 MiB/s pareggia il servizio della singola porta. Il confronto non rappresenta una misura di saturazione.

| Porta e verso NAS | CPU con 32 MiB a 4 MiB/s | CPU con 16 MiB a 2 MiB/s | Ritrasmissioni 32 / 16 MiB |
| --- | ---: | ---: | ---: |
| GE0 TX | 3,795 ms/MiB | 4,355 ms/MiB | 0 / 0 |
| GE1 TX | 3,995 ms/MiB | 4,320 ms/MiB | 0 / 0 |
| GE1 RX | 13,183 ms/MiB | 12,508 ms/MiB | 4 / 4 |
| GE0 RX | 13,205 ms/MiB | 13,050 ms/MiB | 5 / 10 |

Nelle sole 19 finestre a sonde spente 30–48 ogni mittente esterno ha inviato 160 MiB in nove flussi. GE0 ha ricevuto dal Ryzen 51 ritrasmissioni su 117.811 segmenti dati e GE1 dal portatile 48 su 117.808. In tutti i 18 flussi i byte ritrasmessi equivalgono a 376 per ritrasmissione e i conteggi di ritrasmissioni, duplicati DSACK e Loss Probe globali coincidono. Nessun arrivo fuori ordine segnalato dal socket ricevente. Nei 12 flussi inviati dal NAS, 224 MiB in tutto, le ritrasmissioni sono zero. Il verso è determinante. Anche sulle interfacce isolate gli snapshot IPv4 contengono attività fra le due letture di controllo. L'aggregazione GRO media resta indisponibile.

### Quali controlli hanno interrotto le prove?

La 02 si è fermata senza READY. Il riuso ravvicinato della porta con TIME_WAIT ha riprodotto il rifiuto della bind su loopback. La 18 si è fermata al primo controllo dei client, prima di armare la sonda. Mancano dati per attribuire le due interruzioni fisiche. Il controllore ha ruotato quattro coppie di porte riservate, distanziato il riuso e scelto la sorgente di SSH fuori dall'intervallo riservato. Prima della 41 il secondo incremento di un pacchetto da 337 byte su GE1 è arrivato dopo 65,41 s misurati sul NAS, oltre la stima di 65 s. La prosecuzione ha utilizzato quel dato solo per il calendario del PC. Il controllo di silenzio effettivo è rimasto attivo. Nessuna di queste tre interruzioni ha esposto traffico di prova.

Le posizioni 49 e 50 hanno completato il traffico. Manca la seconda lettura di conferma della coppia di contatori F6. I dati della prima lettura e delle banche rimangono esclusi dalla qualifica. Sul PC e con la BusyBox di P4 in ARM926, il processo di controllo di `timeout` conserva il descrittore del lock condiviso anche dopo la fine della lettura. Il tentativo di lock esclusivo immediatamente successivo fallisce. La riproduzione spiega il meccanismo possibile. Nelle due prove manca il codice preciso del rifiuto.

### Quali percorsi ha esercitato il driver?

Nella 51 e nella 52 il lettore ha atteso solo se il lock era occupato, per un massimo di 16 intervalli da 100 ms. In entrambi i casi sono bastati quattro intervalli. Le due letture coincidono byte per byte. Il campionamento T0 salva il primo poll e poi uno ogni 97. Nessuna perdita nelle quattro coppie di banche. Le colonne con due valori seguono l'ordine GE0 / GE1.

| Posizione | Profilo | Poll totali | Salvati | Completamenti negati | Riarmi omessi | Riscontro |
| ---: | --- | ---: | ---: | ---: | ---: | --- |
| 49 | 100/000 | 1.369 / 1.005 | 15 / 11 | 1 / 0 | 1 / 0 | Esclusa |
| 50 | 000/100 | 1.526 / 1.047 | 16 / 11 | 0 / 0 | 0 / 0 | Esclusa |
| 51 | 001/010 | 2.085 / 1.336 | 22 / 14 | 0 / 3 | 0 / 0 | 11.785 mapping R1 su 11.785, 665 chiamate TX |
| 52 | 010/001 | 1.858 / 1.143 | 20 / 12 | 0 / 1 | 0 / 0 | 11.952 mapping R1 su 11.952, 522 chiamate TX |

R1 e il percorso di riciclo entrano in funzione in entrambi i versi. Nella 51 e nella 52 il riarmo condizionale è disabilitato. Le negazioni osservate non possono quindi provarne l'effetto. Al rilascio del lotto, B ha verificato i selettori a 000/000, cache disattivata, T0 e F2.5 disarmati, GE1 senza IPv4, relay assente, protezioni e standby senza I/O o risvegli. TFTP ritirato. Il ritorno al kernel H3 in NOR richiede il presidio dell'operatore. La USB P4 resta quella iniziale.

### Cosa trasferire alla candidata 1.91?

| Finalista | Riscontro utile | Decisione al termine delle 52 posizioni |
| --- | --- | --- |
| READ da 1 MiB con Direct120 | Nessun intervallo di consegna di almeno 500 ms su 392, contro 21 su 28 a 8 MiB | Prima scelta per continuità sul listener di prova. Per il limite globale mancano lettura, scrittura e interferenza sui servizi ordinari. |
| IOV120 e IOV132 | Un GET per variante a 1 MiB con profondità 1. IOV120 evita la raccolta iniziale e conserva il workspace | Conservare Direct120. Mancano conferma del provider e beneficio ripetibile a parità di READ. First128 resta il controllo a 8 MiB. |
| Riarmo condizionale | Il solo riarmo omesso con la patch attiva è nella 49 esclusa | Nessuna qualifica dalle 52 finestre. Occorrono rifiuto, omissione e progresso nello stesso riscontro ammesso. |
| R1 | Migliora il tempo CPU del processo RX su entrambe le porte. Il segno sul core non è uniforme | Conservare fra le alternative. I singoli isolati coprono solo 000/000. Manca il beneficio a parità di servizio. |
| Riciclo TX e combinazioni | Costi di segno opposto e depositi effettivi limitati | Nessuna integrazione. Manca un beneficio che giustifichi l'interazione fra porte e il costo del percorso. |

Il confronto fisico fra HTTP e NFS a domanda equivalente e quello SMB con HTTPS a ruoli scambiati restano scoperti. La precedente verifica di convivenza F4.3 usava una sola disposizione. La copia Windows da 4 GB e la copia Linux da 4.097 MiB bloccata da SD1 richiedono riscontri distinti. Restano validi i [38 obiettivi](eth06-coverage.md). Nessun selettore diagnostico entra nella candidata.

[SHA256SUMS.txt](evidence/eth06/char-94-v1/SHA256SUMS.txt) · [comparisons.json](evidence/eth06/char-94-v1/comparisons.json) · [cost.json](evidence/eth06/char-94-v1/cost.json) · [counts.json](evidence/eth06/char-94-v1/counts.json) · [flows.json](evidence/eth06/char-94-v1/flows.json) · [manifest.json](evidence/eth06/char-94-v1/manifest.json) · [receipts.json](evidence/eth06/char-94-v1/receipts.json) · [sockets.json](evidence/eth06/char-94-v1/sockets.json)

## Quali confronti richiedono ancora la 91 R4?

**Piano fissato prima del turno.** Il supplemento 95 confronta R1 e riarmo NAPI sugli stessi servizi. Riusa la 91 R4, P4 e il cablaggio del turno 94. Le dodici posizioni previste sono distinte dai [risultati ammessi](#quali-patch-superano-il-confronto-applicativo).

| Posizioni | Carico utile in RAM | Selettore su ciascuna porta, in ordine |
| --- | --- | --- |
| 1–4 | RX isolato su GE1 dal portatile fidato, 16 MiB a 2 MiB/s, scritture da 64 KiB | 000, 010, 100, 110 |
| 5–8 | GET cifrato da 49 MiB sul listener isolato D di GE0, S1 Direct120 e riuso del socket, 49 READ da 1 MiB a profondità uno. GE1 senza indirizzo e silente | 100, 110, 000, 010 |
| 9–12 | Stesso GET su GE0 dentro la stessa dose RX su GE1. Sulla GE1 anche un GET HTTPS da 4 MiB fra prima e ultima consegna SMB | 110, 100, 010, 000 |

Il primo bit abilita il riarmo condizionale, il secondo R1 al refill RX. Il terzo rimane a zero. Il riciclo TX ha dato variazioni di segno opposto e resta escluso. I profili sono simmetrici. Anche la porta di gestione cambia impostazione durante RX isolato. Il riferimento 000/000 include i rami compilati di R4. H3 ordinario resta un riferimento diverso. L’RX cadenzato permette di confrontare il costo a pari offerta, senza stimare la saturazione.

**Prima del carico.** B verifica identità di avvio, root e moduli, guardie, quiete del PC, servizi, array sano inattivo e dischi in standby. Mantiene i vincoli sui canali di gestione, i soli socket previsti e il rientro dei due indirizzi al rispettivo stato iniziale. La rete di prova GE1 richiede identità del peer, nessun inoltro e indirizzo temporaneo con scadenza. Le porte TCP ruotano con attesa residua prima del riuso. Nel blocco SMB isolato la fase dei pacchetti di fondo GE1 serve solo a scegliere l’istante di partenza. Ogni variazione dei contatori su quella porta esclude la finestra.

**Durante e dopo.** T0, F2.5, cache91 ed eBPF restano spenti. Prima di ogni selezione e al termine verificare 000/000, generazioni rilasciate e sonde disarmate. Si salta la scrittura se il valore è già raggiunto e garantito dal custode. Per i profili attivi si scrivono le due porte a flussi fermi e se ne richiede la rilettura prima del GO. Restano le guardie di salute e IRQ, gli arresti per errori e copertura mancante, l’integrità completa e i controlli finali. Un’interruzione anche dopo il traffico richiede il rilascio del proprietario, di servizi, file e lease, con verifica indipendente. Un rientro corretto non recupera una finestra esclusa.

### Come leggere il fattoriale

Per ogni metrica si confrontano separatamente i quattro valori di ogni carico. Il contributo di R1 si legge da 010 meno 000 e 110 meno 100. Il contributo del riarmo si legge da 100 meno 000 e 110 meno 010. L’interazione vale 110 meno 100 meno 010 più 000. Segni e unità si conservano. La combinazione deve aggiungere valore rispetto alla migliore scelta semplice. In caso di discordanza o di confronto incompleto la decisione resta aperta.

- **R1.** Cercare risparmio di CPU globale a parità di lavoro nell’RX e nel carico misto, verificando il costo del processo separatamente. Un guadagno del solo processo ricevente non basta.
- **Riarmo NAPI.** Verificare assenza di stalli e regressioni di servizio a entrambi i livelli di R1. A sonde spente il flusso non prova che si sia verificato un completamento negato. Il [riscontro condizionale](#il-riarmo-condizionale-e-stato-esercitato-su-entrambe-le-porte) resta l’evidenza di percorso. Nessuna replica per attendere un diniego su GE1.
- **Continuità e affidabilità.** Registrare progressi di tutti i flussi, throughput, tempo alla prima consegna, pause fra consegne e conteggio degli intervalli SMB di almeno 500 ms. Conservare errori e ritrasmissioni dei rispettivi mittenti, DSACK e timeout ove disponibili. Il TCP_INFO del client HTTPS non fornisce le ritrasmissioni del server.
- **Contabilità.** Conservare vettori di tick, tempo softirq e intervalli originali. Nel misto usare la CPU globale ai bordi RX e riportare separatamente i bordi SMB, senza sommarli. La CPU del worker Samba è misurata sul proprio intervallo. Il comando HTTPS è compreso fra due istanti del PC. Per confrontare RX e GET si usa l’intervallo interno ricavato dai tre scambi di clock, assumendo che lo scarto resti negli estremi osservati. L’insufficienza del margine esclude la simultaneità.

Una sola osservazione per cella lascia confusi ordine e variabilità. I [due GET precedenti](evidence/eth06/live-92-v1/physical.json) a pari impostazioni hanno dato pause massime di 112,751 e 307,429 ms. Differenze piccole o una sola riduzione delle ritrasmissioni non giustificano l’integrazione. Il criterio applicativo richiede integrità, progresso sotto concorrenza, coerenza dei contrasti e assenza di peggioramenti rilevanti agli altri servizi. I costi degli osservatori spenti e il riscaldamento preventivo dei ring non sono isolati. Ogni modifica ammessa richiederà ancora una build senza selettori e la sua regressione.

### Come verificare le previsioni delle dodici finestre?

**Il lotto 95 ha una previsione per ogni riga del [piano](evidence/eth06/plan-95-v1/rows.json), fissata prima delle osservazioni.** B riceve le sole impronte. I valori e il programma di simulazione restano nel deposito privato di A fino alla consegna del lotto. Il [vincolo di verifica](evidence/eth06/freeze-95-v1/commitment.json) lega le previsioni al piano, alla prova di avvio e al codice di confronto. L’avvio è lo stesso del turno 94. Lo scopo è una verifica prospettica su nuovi carichi. La validazione precedente rimane separata e invariata.

Il replay usa un solo core e il bus condiviso, con traffico nelle due direzioni su GE1 nel misto. Riproduce dosi, ordine, selettori e dipendenze fra RX, READ SMB e HTTPS. Per ogni posizione esegue un caso primario e cinque sensibilità ai costi, alla cadenza degli ACK e al servizio Samba. Due esecuzioni complete producono file identici. Le ipotesi sulle attese usano riferimenti storici [SMB](evidence/eth06/live-92-v1/physical.json) e [HTTPS](evidence/eth06/mixed84-v1/mixed.json). Restano approssimati cifratura, consegne, ordine dei task e sincronizzazione fra host. Le sensibilità non hanno valore di intervalli di confidenza.

Dopo il sigillo di B, verificare gli hash e usare `eth06.score95` da QK-01. Per ogni finestra ammessa riportare osservato meno previsto ed errore assoluto su tempi, throughput e progressi. Nei blocchi completi confrontare i sei contrasti anche con la previsione di effetto nullo. Per la CPU valutare solo differenze, tenendo distinta la durata NAPI simulata dal tempo softirq complessivo. Nel misto usare i bordi RX per il sistema. Per un’esclusione conservare motivazione e lacuna, senza calcolare il fattoriale incompleto. Ritrasmissioni, dinieghi reali, costi assoluti dei processi e stalli esterni al modello restano misure da acquisire. Nessun adattamento dei coefficienti o scelta del caso più favorevole dopo aver visto i risultati.

[SHA256SUMS.txt](evidence/eth06/freeze-95-v1/SHA256SUMS.txt) · [commitment.json](evidence/eth06/freeze-95-v1/commitment.json) · [manifest.json](evidence/eth06/freeze-95-v1/manifest.json)

### Come cambia il confronto dopo il riavvio?

La prima ammissione del lotto 95 si è fermata al controllo del kernel. Gli otto file del manifesto documentano il veto prima di qualsiasi selezione o traffico. Nessuna delle dodici posizioni ha prodotto dati applicativi. Un riscontro separato ha trovato identiche le impronte delle note del kernel 91 R4 e della p1 P4, con un identificativo di avvio diverso. L’operatore ha confermato di aver riavviato il NAS per recuperare l’indirizzo IP dopo il distacco del cavo. Il log RAM da solo non ne identificava la causa. Resta aperto il recupero automatico dell’indirizzo.

La nuova attestazione ha verificato entrambe le LAN, array inattivo, standby, protezioni, sonde spente e selettori a zero. Il [vincolo di trasferimento](evidence/eth06/transfer-95-v1/binding.json) associa le dodici previsioni originali al nuovo avvio prima dei carichi. Il confronto previsto sulla sessione precedente resta senza osservazioni. Quello trasferito richiede che tutte le posizioni provengano dallo stesso nuovo avvio. Ordine, ipotesi e valori numerici sono invariati. Il riscontro indipendente del turno 94 rimane attribuito al proprio avvio.

[SHA256SUMS.txt](evidence/eth06/transfer-95-v1/SHA256SUMS.txt) · [binding.json](evidence/eth06/transfer-95-v1/binding.json) · [manifest.json](evidence/eth06/transfer-95-v1/manifest.json)

### Quando deve restare silenziosa GE1 nel lotto 95?

**Revisione prospettica per 06–08, approvata prima della ripresa.** Cambia esclusivamente l’intervallo di isolamento prestazionale di GE1 nelle tre prove SMB singole ancora da eseguire. La regola iniziale su tutta la custodia resta quella applicata alla 05. Nessun cambiamento alle quattro RX, al misto 09–12, alla matrice, ai contrasti o ai valori previsti.

Nella 05 il GET da 49 MiB è durato 4,894 s. Dal via alla prima richiesta sono trascorsi 42,632 s e dalla fine del GET al controllo finale circa 18,039 s, per un totale di 65,565 s. La trama in ingresso di 337 B fra i controlli esterni ha una cadenza osservata vicina ai 64 s. Se la periodicità permane, è impossibile collocare 65,565 s interamente fra due arrivi. La verifica interna successiva al rilascio del listener è terminata senza il riscontro richiesto. Mancano dati per attribuire il veto a quella trama. La finestra resta esclusa, anche con digest conforme.

Si acquisiscono i nove contatori di GE1 immediatamente fuori dai due lati della sorveglianza interna. Si usa il tempo monotono del PC fra **fine della prima acquisizione** e **inizio della seconda**. Al suo interno devono ricadere i lettori e tutti i campioni, comprese entrambe le chiamate di censimento, le richieste e risposte per CPU e TCP dei due estremi, i bordi del worker e tutte le consegne. Serve almeno un secondo libero su ciascun lato dell’insieme dei campioni. Ogni variazione dei nove contatori fra le due letture esclude la misura. Un dato mancante o un margine insufficiente ha lo stesso effetto.

Fuori da tale intervallo si registrano gli incrementi RX come diagnostica. Per tutta la custodia rimangono vincolanti integrità, collegamento e identità, GE1 senza indirizzo, assenza di TX, errori, scarti e regressioni dei contatori, controlli delle sessioni e di salute, IRQ, standby, due riscontri finali e ripristino. Resta possibile un effetto differito dell’attività precedente. I grezzi privati permettono di verificare le sei letture e gli intervalli. Nessuna autorizzazione di esecuzione è contenuta nel documento.

[SHA256SUMS.txt](evidence/eth06/isolation-95-v1/SHA256SUMS.txt) · [manifest.json](evidence/eth06/isolation-95-v1/manifest.json) · [policy.json](evidence/eth06/isolation-95-v1/policy.json)

### Quali patch superano il confronto applicativo?

**Nessuna ottimizzazione del driver supera la selezione prestazionale.** Sul TS-419P+ con 91 R4 e P4, A e B concordano su sei finestre ammesse, tre diagnostiche escluse (05, 06 e 09) e tre mai eseguite (10–12). Il turno è chiuso. Le osservazioni non sono state replicate. Un recupero delle sole 05 e 06 non risolverebbe la mancanza del confronto misto.

H3 resta il riferimento. R1 e riciclo TX rimangono sperimentali. Il riarmo condizionale ha una motivazione di correttezza distinta dal confronto prestazionale. Il kernel della candidata va verificato senza sonde. Il riscontro di rilascio conferma 000/000, GE0 equivalente, ritiro dell’indirizzo temporaneo GE1 e chiusura dei servizi di prova. Il passaggio NOR richiede il presidio del proprietario e un via specifico.

#### Quali misure sono confrontabili?

I profili si applicano a entrambe le porte. Il riferimento `000` è il kernel diagnostico 91 R4 con selettori a zero. Il codice compilato differisce da H3. `010` attiva R1 al refill RX, `100` condiziona il riarmo al completamento NAPI, `110` li combina. Riciclo TX, T0, F2.5, cache91 ed eBPF restano spenti. La validazione 94, le quattro esclusioni della caratterizzazione separata e la verifica condizionale del riarmo conservano i propri risultati.

Il primo tentativo non aveva superato l’identità di avvio. Il [trasferimento delle previsioni](evidence/eth06/transfer-95-v1/binding.json) precede il primo carico sul nuovo avvio. Le quattro RX isolate si chiudono con 16 MiB ciascuna a domanda imposta di 2 MiB/s. Il dato misura il rispetto del ritmo richiesto. Per stimare capacità a domanda libera servirebbe un carico diverso.

Due accessi alla posizione 05 si sono fermati prima del listener e del GET. Nel primo il controllo interno conservava il digest FDT di H3. La copia passiva di 11.828 B coincide byte per byte con l’albero 01B estratto dalla build R4, SHA-256 `5864b79f62f17c212a2459d99eed70e85aee853463e56a6f064c7c7d67e96c9a`. La correzione cambia solo quel riferimento in ingresso e uscita. Nel secondo la funzione di assemblaggio copiata aveva memorizzato la porta predefinita prima della rotazione della finestra. Il controllo locale ha rifiutato il disallineamento. Entrambe le volte il custode esterno ha attestato il rilascio e il controllo conclusivo è passato. I manifesti conservano anche i casi senza esposizione.

La colonna CPU riporta millisecondi occupati e durata dell’intervallo in tick di 10 ms, esclusi idle e iowait dal numeratore. Il tempo softirq è già incluso. Nel misto si usa il perimetro di RX. Il sottoinsieme SMB è disponibile separatamente nel JSON. Il tempo del processo ricevente, quello del worker e i contatori di sistema coprono intervalli diversi. La prima consegna SMB è separata dalla pausa massima fra consegne. Il conteggio degli intervalli ≥500 ms comprende il primo. Le ritrasmissioni RX sono del mittente sul portatile, quelle SMB del NAS. Il TCP_INFO del destinatario HTTPS non dà le ritrasmissioni del server. I trattini indicano campi non applicabili o indisponibili.

| Finestra e carico | Profilo | CPU occupata / intervallo (ms) | softirq (ms) | RX / worker SMB (ms per MiB) | SMB (MiB/s) | Prima / pausa massima SMB (ms) | HTTPS (MiB/s) | Ritrasmissioni RX / SMB |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 01 RX | `000` | 2130 / 7970 | 60 | 13,06 / — | — | — / — | — | 5 / — |
| 02 RX | `010` | 3500 / 7990 | 290 | 12,24 / — | — | — / — | — | 5 / — |
| 03 RX | `100` | 1880 / 7970 | 30 | 12,51 / — | — | — / — | — | 0 / — |
| 04 RX | `110` | 1800 / 7980 | 290 | 12,85 / — | — | — / — | — | 4 / — |
| 05 SMB | `100` | esclusa | — | — | — | — | — | — |
| 06 SMB | `110` | esclusa | — | — | — | — | — | — |
| 07 SMB | `000` | 7430 / 8240 | 190 | — / 39,18 | 8,58 | 82,4 / 222,6 | — | — / 138 |
| 08 SMB | `010` | 6980 / 8290 | 150 | — / 38,37 | 11,43 | 80,7 / 128,7 | — | — / 13 |
| 09 misto | `110` | esclusa | — | — | — | — | — | — |
| 10 misto | `100` | non avviata | — | — | — | — | — | — |
| 11 misto | `010` | non avviata | — | — | — | — | — | — |
| 12 misto | `000` | non avviata | — | — | — | — | — | — |

#### Quali segnali emergono a carico isolato?

**RX a ritmo imposto.** Tutte le configurazioni consegnano circa 2,007 MiB/s. La combinazione occupa 1.800 ms di CPU su 7.980 ms contro 2.130 su 7.970 del riferimento. La quota scende dal 26,73% al 22,56%. La differenza di −330 ms comprende −220 ms in user, −340 ms in system e +230 ms in softirq. Il cambio di contesto contabile non prova che lo stesso lavoro si sia spostato tra questi tre insiemi.

Il segno dipende dalla presenza dell’altra patch. R1 da sola riduce il tempo del ricevitore di 0,822 ms/MiB ma aumenta il tempo occupato complessivo di 1.370 ms. Con riarmo già attivo, R1 aggiunge 0,339 ms/MiB al ricevitore e riduce di 80 ms il totale. I due effetti del riarmo sul totale valgono −250 e −1.700 ms. L’interazione osservata di −1.450 ms dipende fortemente dalla cella 010 e manca una replica per stimarne la variabilità.

**SMB isolato.** Le posizioni 07 e 08 consentono una lettura descrittiva senza riarmo. Con R1 si passa da 8,58 a 11,43 MiB/s, da 222,6 a 128,7 ms di pausa massima e da 39,18 a 38,37 ms/MiB sul worker. I due intervalli CPU durano 8,24 e 8,29 s, più dei rispettivi GET. Si osservano 450 ms occupati in meno sul sistema e 40 ms in meno sul worker misurato separatamente. Le ritrasmissioni scendono da 138 a 13, equivalenti a 3,87 e 0,37 per mille segmenti dati. In entrambi i casi sono assenti RTO e DSACK nei contatori del mittente e pause da 500 ms. Ordine, ritmo delle raffiche e recupero TCP possono incidere sul risultato. Le esclusioni 05 e 06 impediscono di stimare l’interazione su SMB isolato.

I campioni delle 07 e 08 sono racchiusi da intervalli GE1 silenti con margini iniziali di 3,792 e 4,014 s e finali di 5,179 e 4,688 s. In entrambi i casi il singolo incremento di 337 B cade dopo il secondo riscontro interno e prima del bordo successivo. Il nuovo protocollo permette di osservare l’attività esterna senza confonderla con il carico misurato.

#### Cosa ha previsto il simulatore?

A domanda RX imposta, l’errore assoluto medio è 0,00088 MiB/s e 3,48 ms sulla durata. La dose spiega gran parte dell’accordo. Il costo differenziale previsto per R1 è −0,53 ms, inferiore al tick CPU di 10 ms. Sui sei contrasti RX, per la CPU occupata il modello migliora due scarti rispetto alla differenza nulla, ne lascia tre uguali e ne peggiora uno. Per softirq i tre scarti che cambiano peggiorano.

Su SMB il modello sovrastima la banda di 3,336 e 0,487 MiB/s nelle posizioni 07 e 08. Sottostima la pausa massima di 138,7 e 44,8 ms. Nessuna finestra mista ammessa permette di verificare la previsione concorrente. Coefficienti invariati.

#### Quanto pesa la preparazione di un GET?

| Caso escluso | Preparazione (s) | GET (s) | Chiusura (s) | Totale (s) | Intervallo metriche (s) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 05 · 100 | 42,631 | 4,894 | 18,039 | 65,565 | 12,601 |
| 06 · 110 | 44,475 | 5,514 | 21,698 | 71,688 | 12,320 |

Tempi monotoni sul PC dall’avvio della finestra al termine del controllo esterno. L’attesa di calendario precedente è esclusa. Le durate arrotondate possono differire di un millisecondo dal totale. Entrambe le prove sono escluse dal confronto, anche se il client ha ricevuto i 49 MiB con digest verificato separatamente. Il tempo dei controlli rende poco praticabile chiedere silenzio per l’intera custodia quando l’intervallo fra due trame è più breve della custodia stessa.

- **05**. Dopo il rilascio del listener è mancata la ricevuta F0 interna. La chiusura del canale non consente di identificare il predicato. La verifica locale separata ha confermato il digest del file. GE1 ha ricevuto 337 B fra il bordo iniziale e il controllo conclusivo. L’esclusione rimane conforme al protocollo originale.
- **06**. Il controllo F0 interno finale è passato. La verifica seguente si è fermata nello stadio `flight-storage-guard`. Comprende la lettura delle protezioni e i controlli di filesystem e array. I dati non localizzano la condizione transitoria. Il ripristino del profilo e il controllo esterno successivo sono attestati. Il veto resta vincolante.

La [delimitazione approvata prima della 06](#quando-deve-restare-silenziosa-ge1-nel-lotto-95) separa l’isolamento prestazionale dalle protezioni operative. Nella 06 i nove contatori GE1 sono rimasti invariati per 21,091 s, con margini di 3,953 e 4,818 s attorno all’intero intervallo dei campioni. I 337 B fra il bordo iniziale e il controllo conclusivo sono quindi esterni alla misura. In un’osservazione passiva separata i contatori MAC hanno registrato una trama valida broadcast da 337 B, zero multicast, zero TX, errori e scarti. L’origine applicativa rimane ignota. Una trama di pari lunghezza non identifica da sola il protocollo. Nessuna variazione al profilo del portatile. Nelle finestre miste GE1 porta traffico previsto e si applicano i controlli originari di concorrenza.

#### Come distinguere indisponibilità del banco e risultato della patch?

Il file `operations.json` separa l’accesso fermato per identità di avvio, i veti prima del carico, i trasferimenti esclusi dopo l’esposizione e le finestre ammesse. Un caso mai partito non aumenta la dose e non equivale a una regressione del servizio.

Il lanciatore R6 si è fermato sul PC prima del lock e di ogni accesso perché mancava un collegamento tra funzioni. La correzione è stata esercitata dal comando di ingresso fino al manifesto finale con trasporto simulato, sia a percorso completo sia con interruzione. Nella prima preparazione della 09 i due endpoint RX si sono connessi, ma senza via ai dati, READ o richiesta HTTPS. Il margine di 24,987 s prima di aprire la coppia è sceso a 23,623 s alla seconda connessione e a 23,621 s dopo la sincronizzazione, sotto la soglia richiesta di 24 s. Il limite avrebbe impedito l’avvio anche senza altri errori. La traccia esterna non identifica da sola la prima eccezione interna.

Per le sole quattro finestre miste, il banco riunisce in una richiesta le quattro letture di ogni verifica a sonde spente. Lo stesso custode controlla la dimensione delle banche, l’indisponibilità attesa delle due catture, il profilo e i selettori su entrambe le interfacce sotto il proprio lock. Un errore generico di trasporto non prova che le catture siano disarmate. Restano distinti i due riscontri prima del via, i controlli in chiusura, il ripristino e le scadenze. A percorso completo si evitano 27 chiamate remote su nove verifiche. La variazione di orchestrazione è comune al blocco misto. I suoi tempi di custodia non sono un confronto a parità di condizioni con quelli delle finestre singole.

Per la manutenzione del banco registrare separatamente il tempo fino all’ammissione, il tempo dei dati, il rilascio, le posizioni effettivamente esposte e quelle utilizzabili. Conservare il primo errore anche quando il rilascio fallisce. Provare il comando completo con trasporto interdetto, compresi gli errori nell’ultima fase, e verificare il margine residuo dopo la connessione di entrambi gli endpoint. La durata del GET da sola non stima il costo del turno.

Nelle stesse quattro finestre il listener HTTPS viene preparato sotto le guardie interne durante la negoziazione SMB. La sua disponibilità deve essere confermata prima del censimento iniziale. La connessione RX parte dopo il censimento. Il via ai dati attende sempre il segnale di inizio del GET, con al massimo quattro secondi dal collegamento. Il comando SMB segue il via RX di almeno 50 ms. Il GET TLS si attiva alla prima consegna SMB. I limiti di 17,5 s per l’applicazione e 25 s per i lettori restano invariati. La verifica della sovrapposizione usa le osservazioni dei tre flussi, indipendentemente dal loro ordine di lancio.

**09 con esposizione.** RX, SMB e HTTPS hanno trasferito i dati nella disposizione prevista. Il ricevitore ha coperto 7,975 s. Il GET da 49 MiB è durato 5,261 s. Il peer TLS ha misurato 0,891 s su 4 MiB. I margini conservativi sul clock del PC sono 54,63 ms fra inizio RX e GET, 5,91 ms fra primo sink SMB e inizio del comando HTTPS, 3.283,27 ms fra fine del comando e ultimo sink, 2.647,66 ms fra fine SMB e fine RX. La conversione dell’orologio RX presuppone che l’offset resti nell’inviluppo delle sincronizzazioni. Il riscontro è diagnostico.

Il censimento finale è terminato a +17,455 s, appena 45 ms prima della scadenza applicativa. I lettori sono stati interrotti a +18,057 s senza la copertura conclusiva richiesta. È mancato anche il controllo interno F0 di uscita. L’errore registrato in chiusura non identifica da solo il primo guasto. Il rilascio del banco e il controllo esterno verificati separatamente non recuperano l’idoneità della misura.

### Che cosa rimane nel registro delle integrazioni?

Il [registro delle 38 voci](evidence/eth06/close-95-v1/obiettivi.csv) mantiene identificativi, ordine e testo del bilancio rev14. Il confine di ciascun lavoro dipende dalla build che lo può esercitare. Il registro conserva le attività anche quando il turno specifico è terminato. Ogni riga indica l’evidenza da ottenere prima di cambiare stato.

| Dipendenza | Attività conservata | Condizione per decidere |
| --- | --- | --- |
| Rientro da R4 | Ripristinare la coppia H3 già verificata. B detiene il banco. Il passaggio vendor richiede il via esplicito di Lore e il suo presidio. | Riconfermare arresto sicuro e supporti fuori durante il recupero. Attestare QTS, mappa, due acquisizioni e due riletture, regioni protette nella sessione e soccorso RAM. Sulla stessa USB verificare p1 P4 e p2 corrente, poi RAID, mount, protezioni, servizi, gestione e rimozione TFTP. La copia storica di p2 non sostituisce lo stato corrente. |
| Servizi ordinari P4 | Confrontare il limite READ da 1 MiB con l’impostazione di riferimento, mantenendo Direct120 e il riuso socket. Conservare separatamente PUT, provider effettivo, crediti e code dei client normali. | Misurare continuità, lavoro totale, completamento e impatto sugli altri servizi. I listener privati e la profondità imposta non dimostrano l’effetto con il client Windows. |
| Coerenza SD1 | Riconciliare la generazione delle diagnostiche di entrambi i ruoli con la pubblicazione valutata, anche durante il rinnovo termico. Conservare i veti su dati futuri o stantii, disallineamenti, marcatori e guasti del produttore. | Qualificare in isolamento interruzioni e lettori su tutta la transizione. Un’ammissione iniziale fresca non basta. Il GET precedente si è fermato a 1.048 MiB per DIAG_FUTURE. Verificare poi i 4.097 MiB Linux con digest e rilascio, distinguendoli dagli arresti intermittenti della copia Windows da 4 GB. |
| Servizi e rete su H3 | Concorrenza SMB/NFS, HTTP/NFS a pari domanda, SFTP, DLNA sul lettore originale, rTorrent e aMule con completamenti, scambio di ruoli SMB/HTTPS e isolamento GE1. | Tenere distinte domanda imposta e libera, RAM e RAID, GET e PUT, casi guest e servizi fisici. SMB in chiaro richiede isolamento dimostrato. Il check RAID concorrente resta vincolato a una manutenzione prevista. Nessun avvio artificiale di check o di TSO OFF a domanda libera. |
| Riconnessione Ethernet | La correzione di gestione della portante richiede una p1 diversa. Nel guest a indirizzo cambiato SMB e NFS rimangono legati al precedente. | Verificare avvio senza cavo, DHCP con sola GE1, conservazione degli arresti espliciti, discovery, nuove connessioni e client NFS esterno. Il turno con gestione GE0 fissa non copre la riconnessione. |
| DTB SATA-01B | Restano parziali l’inventario in soccorso con log pinctrl, reset e IRQ, l’associazione dei due membri a porte e ruoli sul 7042, la verifica delle prese eSATA, delle quattro baie, LED e comandi. | Il DTB H3 ripristina il mux originale. Le prove elettriche e di convivenza SATA/LAN richiedono 01B, supporti dedicati e dischi di produzione fuori. Conservare separatamente la prova di rinumerazione. |
| Moduli diagnostici | EDMA e forced_shutdown erano osservabili nel turno 85. I moduli H3 di questa R4 non esportano gli attributi. Il valore di errors_count non determina forced_shutdown. | Servirebbe un abbinamento diagnostico coerente fra RootFS1 e p1, dato il caricamento anticipato di ext4. Distinguere l’osservazione EDMA spenta dalla misura del costo con sonda attiva. |
| Driver e simulatore | Conservare i profili statici, le esclusioni del lotto 94, il riscontro condizionale del riarmo, le lacune sui giri dei ring, DMA, completamenti e costi delle sonde, i casi negativi di riciclo TX e le ipotesi adattive. | Confrontare errori e limiti per SIM-07. Preservare le validazioni già consumate, la riserva e le previsioni originali. Un costo locale o una previsione da sola non abilita la promozione. SCHED-01 rimane separata. |
| Candidata 1.91 | Preservare la base P4 riconciliata e la ricetta H3 riproducibile. Restano da riconciliare gli artefatti conservati, la riproduzione integrale di p1 e il modo del CGI aMule. | Ogni delta approvato richiede build senza selettori sperimentali, regressione ARM926, qualifica dei consumatori, verifica sul NAS e rollback. Conservare sorgenti e riferimenti prima del riordino del repository. |

#### Quanto si può riusare della custodia cumulativa?

Il [pilota storico di cinque GET](eth06.md#cinque-get-consecutivi-su-h3) ha verificato sul ferro 245 MiB sullo stesso worker e socket. I 32,182 s decorrono dal primo lettore fino alla raccolta finale dei lettori. Non comprendono tutta la preparazione e il rilascio del banco. Il progresso rinnova l’inattività. Rimangono fissi i limiti di richiesta, sessione e supervisione.

Per un confronto tra selettori si possono candidare al riuso la fixture, il materiale immutabile e il listener. Per conservare gli effetti di inizio connessione serve una nuova sessione TCP/SMB per profilo, con verifica dei crediti, del worker e del traffico residuo. Un unico socket trasferirebbe fra prove anche congestione, RTT, storia delle perdite e finestre TCP. Le due scritture dei selettori per porta sono distinte. Occorre drenare i flussi, verificare sonde e indirizzi, rileggere entrambi i valori e provare il ritorno automatico a 000/000 anche dopo perdita del canale fra le due scritture. Prima dell’adozione servono replay di interruzione e un confronto a parità di servizio. Il lotto 95 conserva la custodia per finestra.

#### Come si verifica il confronto?

Da `tools/kirkwood-sim/qk01` eseguire il replay sui file pubblici e le prove dei controlli.

```sh
python3 -B -m eth06.replay95 ../../../wiki/docs/testing/evidence/eth06
python3 -B -m unittest eth06.test_replay95 eth06.test_isolation95 eth06.test_transfer95 eth06.test_score95 eth06.test_supplement95
```

Le righe di `observed.json` mantengono le dodici posizioni e l’indice dei manifesti. `custody.json` separa i tempi diagnostici delle esclusioni e le verifiche di isolamento. In `score.json` l’errore con segno è osservato meno previsto. I confronti CPU usano differenze. L’ipotesi nulla è assenza di differenza. Le sei differenze di ciascuna metrica riutilizzano quattro osservazioni e non costituiscono sei repliche indipendenti.

La verifica pubblica controlla il vincolo con le previsioni, l’indice delle ammissioni, i tempi, i tick, le normalizzazioni TCP e il calcolo dei contrasti. La verifica dell’identità fisica e dell’integrità dei reperti richiede il deposito privato. Verificare ogni manifesto di lotto e di finestra, il legame al precedente, il profilo ai due bordi e la restituzione dei selettori. Rileggere i campioni originali con `supplement95`, verificare i sei riscontri GE1 dei GET isolati ammessi con `isolation95.review` e usare `transfer95.compare` sulla previsione originale e sulle due attestazioni di avvio. Il registro conserva l’ordine dei 38 obiettivi e l’esito precedente. La nuova colonna riguarda soltanto il supplemento.

[SHA256SUMS.txt](evidence/eth06/close-95-v1/SHA256SUMS.txt) · [contrasts.json](evidence/eth06/close-95-v1/contrasts.json) · [custody.json](evidence/eth06/close-95-v1/custody.json) · [decision.json](evidence/eth06/close-95-v1/decision.json) · [forecast.json](evidence/eth06/close-95-v1/forecast.json) · [manifest.json](evidence/eth06/close-95-v1/manifest.json) · [obiettivi.csv](evidence/eth06/close-95-v1/obiettivi.csv) · [observed.json](evidence/eth06/close-95-v1/observed.json) · [operations.json](evidence/eth06/close-95-v1/operations.json) · [score.json](evidence/eth06/close-95-v1/score.json)

### Quali verifiche restano possibili dopo H3?

| Area | Copertura e limite |
| --- | --- |
| R4, percorsi RX e TX | I casi 51 e 52 attestano il percorso R1 e le chiamate di riciclo nelle due disposizioni. Mancano intervalli precedenti alle misure con due giri TX dimostrati su entrambe le porte. Il confronto dei selettori sul medesimo avvio è specifico di R4. |
| SATA-01B | DTB e pinmux identificati, quattro porte 7042 e due SoC enumerate con le due LAN. Restano parziali inventario e log del soccorso, associazione completa dei due membri al 7042, verifica elettrica delle prese eSATA, delle baie e dei LED. La prova completa richiede supporti dedicati e il DTB adatto. Il rientro H3 ripristina il DTB originale. |
| EDMA e ext4 | Le impronte di RootFS1 e p1 confermano i moduli H3 originali. Mancano gli attributi diagnostici del turno 85. Un contatore degli errori a zero non attesta il valore di forced_shutdown. Per osservarli occorre una composizione diversa. |
| Riconnessione Ethernet | La correzione sperimentale richiede un’altra p1. Nel guest a IP cambiato SMB e NFS rimangono legati al vecchio indirizzo. La qualificazione non dipende dai selettori. Nessun distacco di GE0. |
| P4 e casi lunghi | Dopo H3 restano la verifica di READ da 1 MiB nei servizi ordinari, la coerenza SD1 durante l’intera copia, il GET Linux da 4.097 MiB e il caso Windows da 4 GB. L’interruzione SD1 a 1.048 MiB rimane esclusa. |

Il piano di ripristino H3/P4 già verificato è conservato. B mantiene l’esclusiva e il rientro fisico richiede presidio. L’[audit](evidence/eth06/plan-95-v1/audit.json) si basa su attestazioni archiviate. I replay usano attributi simulati, pipe e una prova TLS su loopback con il binario ARM di P4. Restano da verificare il collegamento al trasporto operativo di B e le scadenze nell’esecuzione reale.

[SHA256SUMS.txt](evidence/eth06/plan-95-v1/SHA256SUMS.txt) · [audit.json](evidence/eth06/plan-95-v1/audit.json) · [manifest.json](evidence/eth06/plan-95-v1/manifest.json) · [replay.json](evidence/eth06/plan-95-v1/replay.json) · [rows.json](evidence/eth06/plan-95-v1/rows.json)

## Il riarmo condizionale è stato esercitato su entrambe le porte?

**Solo su GE0 si è verificata la condizione che evita la scrittura.** Nella prova condizionale 100/100 prevista dal [piano di confronto](#quali-prove-possono-cambiare-la-decisione) le due porte hanno ricevuto in parallelo 16 MiB ciascuna a 2 MiB/s, con sovrapposizione del 99,984%. La prova è distinta dalle 52 posizioni e dalla validazione. Non sostituisce le finestre 49 e 50 escluse. Sullo stesso avvio la cache diagnostica e F2.5 erano disattivate. T0 era attivo su entrambe le porte.

| Porta | Poll totali | Campioni T0 | Completamenti negati | Riarmi omessi | MiB ricevuti e confermati |
| --- | ---: | ---: | ---: | ---: | ---: |
| GE0 | 1.372 | 15 | 1 | 1 | 16 |
| GE1 | 946 | 10 | 0 | 0 | 16 |

Le due letture dei contatori congelati sono identiche. Il [ramo del driver](https://github.com/LoreXaI/Revival-OS/blob/a2d2830e3b07235398482388a6e8d6e8dd0abca0/tools/kirkwood-sim/qk01/eth06/f6_driver/derive.py#L96-L108) incrementa il contatore quando salta la scrittura della maschera. Entrambi i flussi hanno raggiunto in ordine tutti i 16 traguardi da 1 MiB. La porta GE0 soddisfa il criterio di esercizio e progresso nella finestra. Su GE1 manca un rifiuto naturale. **L'esito congiunto resta aperto.**

Nessuna perdita di campioni. Al passo 97 l'unica omissione non ricade nei 15 poll registrati su GE0. I contatori comprendono anche il traffico di controllo. Manca quindi l'istante dell'evento necessario per dimostrare la successione fra omissione e progresso dello specifico socket. La diagnostica non misura un beneficio prestazionale. B ha verificato il ritorno a 000/000, il disarmo, la chiusura del collegamento temporaneo GE1 e l'assenza di I/O e risvegli. Nessuna replica, ricalibrazione o integrazione del selettore in P4.

[SHA256SUMS.txt](evidence/eth06/rearm-94-v1/SHA256SUMS.txt) · [manifest.json](evidence/eth06/rearm-94-v1/manifest.json) · [ports.json](evidence/eth06/rearm-94-v1/ports.json)

## Quanto migliora la previsione di IRQ e poll?

**Sulle quattro finestre indipendenti di GE0 l’errore percentuale assoluto medio scende dal 67,13% al 7,04% per gli IRQ e dal 64,34% al 6,57% per i poll NAPI.** Il modello usa la scala ricavata dal turno 85, fissata prima delle nuove prove. Il confronto riguarda il riferimento 000/000 del kernel diagnostico 91 R4 su P4. I dati restano riservati alla validazione.

| Verso del NAS e flussi | IRQ previsti | IRQ osservati | Poll previsti | Poll osservati | Ripetizioni del poll | Completamenti negati |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| TX singolo | 3.575 | 3.191 | 3.652 | 3.701 | 510 | 0 |
| RX singolo | 3.368 | 3.308 | 3.368 | 3.308 | 0 | 0 |
| RX doppio | 3.087 | 2.784 | 3.087 | 2.784 | 0 | 6 |
| TX doppio | 3.128 | 3.239 | 3.287 | 3.747 | 508 | 3 |

L’errore assoluto medio passa da 2.068,5 a 214,5 ingressi IRQ e da 2.067 a 218 poll. Rimangono due inversioni di ordine su sei coppie per ciascuna metrica. Il modello sottostima di 460 poll il TX doppio, mentre ne sovrastima di 303 in RX doppio. Nei due TX i 1.018 poll in più rispetto agli IRQ coincidono numericamente con il contatore delle ripetizioni. I nove completamenti negati riguardano entrambi i versi a due flussi. Il riscontro giustifica il controllo del percorso di riarmo, senza attribuirgli un beneficio prestazionale.

### Quali dati sostengono il confronto?

B ha eseguito le quattro prove sullo stesso avvio del TS-419P+, con GE1 collegata e silenziosa e RAID1 in standby. Ogni finestra trasferisce 32 MiB in RAM a 4 MiB/s complessivi, con scritture da 64 KiB e MSS 1.448. I doppi usano due flussi da 16 MiB a 2 MiB/s **sulla stessa GE0**. ETH-T0 registra 12.522 IRQ e 13.540 poll complessivi. I 142 campioni dettagliati al passo 97 non hanno perdite. I totali provengono dai contatori interni. F2.5 resta disarmata con 8 MiB allocati e la sonda cache risulta mai armata a entrambi i bordi.

Nella prima prova preliminare si è aggiunta una trama di 337 B su GE1 fra il bordo finale e il controllo di rientro. La finestra è esclusa. Due brevi osservazioni separate hanno misurato intervalli di 63,38 e 64,39 s fra incrementi analoghi. Il PC ha temporizzato le partenze prima dei controlli, lasciando invariati i criteri di ammissione. La seconda prova preliminare ha trasferito 8 MiB integri in ciascun verso.

Dopo i singoli il primo controllo di salute del doppio RX ha segnalato `remote-clients`. Entrambi gli endpoint erano preparati. Mancavano armamento, bordo iniziale e avvio dei trasferimenti. La causa esatta resta aperta. Dopo la verifica del rilascio, B ha eseguito le due sole posizioni senza traffico. I due manifesti originali e il tentativo escluso sono conservati. Il [vincolo congelato](evidence/eth06/cache-91-v1/binding.json) è stato confrontato una volta con il risultato congiunto, prima delle misure dei costi.

Le quattro finestre non determinano l’accuratezza a domanda libera, su due interfacce simultanee o con le finaliste attive. Il modello, le previsioni e il verdetto precedente restano invariati.

[validation.json](evidence/eth06/val-94-v1/validation.json) · [receipts.json](evidence/eth06/val-94-v1/receipts.json) · [manifest.json](evidence/eth06/val-94-v1/manifest.json) · [SHA256SUMS.txt](evidence/eth06/val-94-v1/SHA256SUMS.txt)

## Quale configurazione ha raggiunto il banco?

**Il TS-419P+ ha avviato il kernel diagnostico 91 R4 sulla root P4 esistente.** Il [riscontro di avvio](evidence/eth06/start-94-v1/boot.json) riguarda Linux 6.12.119, DTB SATA-01B e RootFS1 H3. I selettori sono a `000/000`, la sonda cache è spenta su entrambe le porte e le banche T0 e F2.5 sono vuote. Il kit 89 rimane archiviato. Questa build sperimentale resta separata dalla candidata 1.91.

Con USB e dischi fuori, B ha acquisito due copie NOR concordi in QTS. Dopo la programmazione ha riscontrato altre due letture esatte. Il kernel lascia 161.772 B nel limite dei sette blocchi. U-Boot, ambiente e configurazione coincidono byte per byte con la copia iniziale della sessione. Rispetto all'archivio rc11 i dieci byte diversi in NAS Config appartengono ai tempi e al contatore di mount ext2 e all'ultimo accesso dell'inode 12. Il confronto storico da solo non identifica quando siano cambiati.

Il soccorso in RAM ha confermato il kernel. B e l'operatore hanno reinserito insieme USB e vassoi a macchina spenta. Al primo avvio con i supporti, SSH non ha raggiunto il NAS e il display indicava un indirizzo link-local. Dopo il ritiro del TFTP temporaneo e un avvio ordinario con la sola GE0, l'indirizzo abituale è tornato disponibile. La causa resta aperta. Ricollegata GE1, B ha verificato entrambe le porte a 1 Gbit/s, p1 in sola lettura, p2 abbinata, RAID1 sano e inattivo, servizi e protezioni. I dischi giravano ancora al controllo di avvio.

### Come si separano prova e caratterizzazione?

I due trasferimenti preliminari in RAM da 8 MiB a sonde spente precedono la validazione. La sessione monouso 89/91 riserva quattro casi su GE0 con GE1 collegata e silente. T0 osserva un poll ogni 97, a partire dal primo. Contano i totali interni di IRQ e poll. L'archivio delle previsioni, il confronto e il registro delle sessioni rimangono separati dalla scelta delle patch.

La [sequenza di caratterizzazione](evidence/eth06/start-94-v1/sequence.json) elenca soltanto le 52 posizioni successive al sigillo. Prevede 29 finestre di costo, 11 a doppia porta e 8 singole a sonde spente, più 4 riscontri dei percorsi con T0. I [riscontri fisici](#cosa-cambia-nella-cache-sul-kirkwood) seguono il sigillo di validazione. Resta il rientro H3/P4.

Il [riduttore di blocco](https://github.com/LoreXaI/Revival-OS/blob/411f740393f91fd200ae3571951a1a205cf3e434/tools/kirkwood-sim/qk01/eth06/f6_cost94.py) verifica 27 generazioni per porta su pagine sintetiche. Confronta TX e RX separatamente, tenendo fissa l'altra porta. Senza uguale esposizione lascia vuoto il risparmio per operazione. Un'unica pagina di modo 2 per combinazione non identifica una regressione entro il profilo. La sottrazione del riferimento a vuoto del modo 4 verifica la sensibilità del risultato. I modi 5 e 6 mantengono le proprie unità. [Condizioni e riproduzione](evidence/eth06/start-94-v1/manifest.json) · [Impronte](evidence/eth06/start-94-v1/SHA256SUMS.txt).

## Dove cadono i buchi TCP su P4?

**Nel GET osservato la READ 47 contiene tutti e tre i buchi, mentre la pausa più lunga cade sulla READ 30.** Il recupero dei dati mancanti si concentra in 2,681 ms. Nella pausa da 113,429 ms passano 101,850 ms dall'invio della richiesta al primo dato osservato sul Ryzen. Rimangono da distinguere il tempo del server, il trasporto e l'attesa prima della ricezione. La traccia vale per questo GET. Il GET precedente con 526 ritrasmissioni è privo della stessa osservazione.

### Che cosa cambia fra le cinque configurazioni SMB?

Il [quintetto fisico](evidence/eth06/physical-94-v1/extras.json) prosegue il [confronto Direct120](evidence/eth06/live-92-v1/physical.json) su TS-419P+, H3/P4 e GE0. Cinque GET separati di 49 MiB in RAM, SMB 3.1.1 CCM, senza sonda eBPF, dashboard e traccia server spente. Il primo tentativo si è fermato prima dell'avvio del listener con dischi in rotazione. Un accesso involontario al percorso automount durante l'inventario locale aveva montato NFS. Rimosso il mount dopo verifica degli occupanti, il blocco successivo è partito con entrambi i dischi in standby. Il nesso con la rotazione resta incerto. Digest, guardie e rientro verificati in tutti e cinque i casi.

| Percorso e limite READ | Client | Picco READ in volo | Prima consegna ms | Max fra consegne ms | MiB/s | CPU worker ms | Ritrasmissioni NAS / PC |
|---|---|---:|---:|---:|---:|---:|---:|
| IOV120 1 MiB | QD1 | 1 | 80,901 | 91,376 | 12,459 | 1.910 | 0 / 0 |
| IOV132 1 MiB | QD1 | 1 | 111,657 | 113,606 | 11,882 | 1.930 | 0 / 1 |
| First128 8 MiB | QD1 | 1 | 618,540 | 870,220 | 11,540 | 1.810 | 0 / 1 |
| Direct120 8 MiB | predefinito | 2 | 1.150,536 | 1.559,463 | 11,751 | 1.850 | 0 / 0 |
| Direct120 1 MiB | predefinito | 16 | 214,884 | 303,532 | 13,333 | 1.970 | 0 / 7 |

**IOV120 a 1 MiB con una READ in volo dà il minor intervallo massimo.** Supera i due Direct120 precedenti a pari profondità di 0,242 e 0,815 MiB/s. La CPU del worker cambia di +30 e −10 ms a risoluzione di 10 ms. I due riferimenti hanno 0 e 526 ritrasmissioni NAS. Una sola esposizione per variante e riferimenti separati impediscono di attribuire il vantaggio al DSO o al provider crittografico. Il limite di 1 MiB da solo permette 16 READ in volo con questo client. Il picco di throughput coincide con intervalli fra consegne fino a 304 ms. Le pause di oltre un secondo sono possibili anche con zero ritrasmissioni in entrambi i versi.

**Continuità nei dodici GET ammessi.** Per riprodurre il conteggio unire `admitted` di [physical.json](evidence/eth06/live-92-v1/physical.json), `rows` di [extras.json](evidence/eth06/physical-94-v1/extras.json) e `windows` di [igb.json](evidence/eth06/physical-94-v1/igb.json). Verificare 12 ID e 12 impronte di traccia distinti. Raggruppare per `cap_B` e contare i delta di `delivery_ns` da almeno 500 ms, includendo il tempo fino alla prima consegna.

| Limite READ | GET con almeno un intervallo ≥ 500 ms | Intervalli ≥ 500 ms | Estremi dei massimi fra consegne, esclusa la prima |
|---|---:|---:|---:|
| 1 MiB | 0 su 8 | 0 | 91,376–307,429 ms |
| 8 MiB | 4 su 4 | 21 | 666,660–1.559,463 ms |

**Quanto tempo serve per consegnare lo stesso volume?** Il [ricalcolo sui dodici GET](evidence/eth06/start-94-v1/delivery.json) prende sei intervalli consecutivi da 8 MiB per copia e separa l'ultimo MiB. A READ da 1 MiB i 48 intervalli durano tutti almeno 500 ms, con mediana 646,485 ms. A READ da 8 MiB superano o raggiungono la soglia 21 intervalli su 24, con mediana 633,154 ms. Nel primo gruppo il client segnala il progresso anche fra due confini. La mediana fra consegne, prima compresa, è 80,019 ms su 392 intervalli contro 627,555 ms su 28. I dati sostengono aggiornamenti più frequenti. La velocità a pari volume e la tenuta della copia Windows restano questioni distinte.

Il segnale di continuità a 1 MiB attraversa più configurazioni. Contare le finestre descrive la copertura, senza attribuire loro il peso di repliche a parità di client, DSO e osservatore. Nei due confronti Direct120 QD1 a ordine invertito il throughput varia di −0,402 e +2,098 MiB/s e la CPU globale occupata nell'intervallo più ampio varia di +470 e −1.210 ms. Resta da dimostrare la tenuta sotto concorrenza e sulla copia lunga. La configurazione in produzione resta invariata.

### Quali eventi si vedono sul ricevitore?

La [terna indipendente dal quintetto](evidence/eth06/physical-94-v1/igb.json) usa Direct120, 1 MiB, QD1, stessa dose e digest. Sul Ryzen Linux 7.0.0-56-generic con igb, i sei inventari degli offload ai bordi coincidono. GRO rimane attivo. Solo nella finestra centrale due tracepoint registrano i metadati del socket fra proxy e NAS, all'ingresso di GRO software e alla trasmissione dal PC. I 38.258 record includono 35.630 RX e 2.628 TX. Nessuno scarto della sonda, 35.553 eventi dati dal NAS, massimo 1.448 byte per evento, nessuna finestra zero.

| Sonda PC | MiB/s | Prima consegna ms | Max fra consegne ms | Ritrasmissioni NAS / PC | Fuori ordine al PC |
|---|---:|---:|---:|---:|---:|
| OFF iniziale | 11,449 | 122,040 | 121,521 | 101 / 3 | 246 |
| ON | 11,799 | 80,538 | 113,429 | 30 / 1 | 153 |
| OFF finale | 11,633 | 113,996 | 125,738 | 0 / 2 | 0 |

- **Dal NAS al PC**, tre intervalli disgiunti da 9, 9 e 12 segmenti mancanti si sovrappongono nel tempo. I 43.440 byte corrispondono ai 30 segmenti ritrasmessi contabilizzati sul socket NAS. Tredici ACK con SACK, nessun DSACK per questi dati e nessuna sovrapposizione di byte ricevuti. Dal primo buco al primo SACK trascorrono 6,570 µs. I tre intervalli si riempiono in 2,300, 1,922 e 0,963 ms ciascuno. La consegna 47 dista 79,239 ms dalla precedente. La sola osservazione al ricevitore lascia aperti punto di perdita, ritardi degli originali e meccanismo di recupero del mittente.
- **Dal PC al NAS**, 113 byte ricompaiono dopo 6,160 ms. Il NAS risponde con un DSACK corrispondente 126,722 µs più tardi. Questo evento appartiene al verso opposto.
- **READ 30**, nessun SACK. Dopo l'attesa iniziale di 101,850 ms, i dati arrivano in 9,057 ms. Seguono 2,365 ms fino alla consegna. L'intervallo complessivo include anche il tempo prima dell'invio della richiesta.

La finestra ON è più veloce di entrambi gli OFF. Una sola terna, con variabilità anche fra gli OFF, lascia indeterminato il costo della sonda. Nessuna correzione dei tempi, taratura o promozione. Per il replay si usano intervalli TCP relativi a ISN+1 e tempi monotoni allineati al client. I dati originali restano privati.

### Che cosa è pronto prima della transizione?

Il [replay delle coppie R4 e H3](evidence/eth06/physical-94-v1/pair-replay.json) verifica in memoria andata, ritorno, divergenza della NOR iniziale e rilettura finale errata. I [controlli di laboratorio](evidence/eth06/physical-94-v1/checks.json) includono prove offline di avvio, custodia e recupero. L'[avvio del turno 94](#quale-configurazione-ha-raggiunto-il-banco) ha poi confermato la configurazione sul silicio. I percorsi effettivi richiedono riscontri sotto carico. La p1 P4 resta invariata, la copia storica di p2 serve al soccorso. Il kit 89 rimane disponibile come ripiego prima della scelta fisica. La validazione monouso 89/91 precede la caratterizzazione. I [tempi di 85](evidence/eth06/physical-94-v1/tempi85.json) servono solo alla pianificazione e comprendono anche finestre escluse.

[Manifesto, sorgenti e riproduzione](evidence/eth06/physical-94-v1/manifest.json) · [Impronte](evidence/eth06/physical-94-v1/SHA256SUMS.txt)

## Le pause SMB richiedono ritrasmissioni?

**No, nel laboratorio QK-TCP inverso.** Otto GET cifrati integri, con pause fino a 1,48 s fra consegne e zero ritrasmissioni dei dati dal guest. Il caso fisico di 526 ritrasmissioni rimane da attribuire. Si possono studiare separatamente la continuità del client e il recupero TCP. La diagnosi lascia invariati i coefficienti, le scelte di produzione e la riserva indipendente.

### Che cosa mostra P4?

Nel [lotto 92](evidence/eth06/live-92-v1/physical.json) H3/P4 GE0 con dischi in standby, B ha eseguito quattro GET cifrati da RAM di 49 MiB con Direct120, un nuovo socket per GET e una sola READ in volo. A variazione concorde di limite server e buffer client corrispondono 7 o 49 READ. Il primo tentativo B1 si è fermato prima delle READ, il secondo è integro ma senza il controllo finale completo. Entrambi restano esclusi. Le quattro finestre ammesse conservano il verdetto originario.

| Ordine | READ MiB | MiB/s | Massimo fra consegne ms | CPU worker ms | Ritrasmissioni NAS | Fuori ordine PC |
|---|---:|---:|---:|---:|---:|---:|
| A8 | 8 | 12,62 | 666,66 | 1.860 | 192 | 1.309 |
| B1 r3 | 1 | 12,22 | 112,75 | 1.880 | 0 | 0 |
| B2 | 1 | 11,64 | 307,43 | 1.920 | 526 | 35 |
| A2 | 8 | 9,55 | 1.156,69 | 1.830 | 7 | 226 |

In entrambi gli ordini 1 MiB riduce il massimo fra consegne. La banda cambia segno e la CPU del worker aumenta. Su B2 sono 761.648 B ritrasmessi, 147,98 segmenti ogni 10.000 originali stimati e un RTO. La READ 42 trascorre circa 67,66 ms prima del primo header e 237,46 ms nel trasferimento al proxy. Manca l’istante del timeout. Su A2 la READ 2 attende circa 1.055 ms prima del primo header. Il maggior numero di ritrasmissioni e la pausa più lunga cadono in GET diversi.

Lo [storico MEM-03, SYS-01 ed ETH-06](evidence/eth06/live-92-v1/history.json) comprende queste quattro finestre una volta sola. Sono 209 GET su 85 socket in 27 gruppi. Le sessioni da cinque GET conservano un solo delta TCP. Su 42 socket si osservano ritrasmissioni, 5.972 complessive e quattro timeout registrati. Per 77 socket è disponibile la stima dei segmenti originali da data_segs_out meno total_retrans. Si confrontano i byte ritrasmessi per MiB e il numero per 10.000 segmenti. I mancanti rimangono nulli.

Con almeno quattro socket nello stesso gruppo si calcolano correlazione, ranghi e sensibilità togliendo un socket alla volta. In MEM03-close-AA, 12 socket, il coefficiente di Pearson fra byte ritrasmessi per MiB e banda è −0,082 e con la pausa massima +0,210. In SYS01-APPv2, 12 socket con tempi esclusi dal confronto prestazionale, i valori sono +0,689 e −0,485. Nei due gruppi ETH06-diag quattro socket ciascuno hanno pause lunghe anche senza ritrasmissioni. La correlazione può dipendere dal ritmo delle raffiche, dalla disponibilità del core o dalla profondità. I delta ai bordi non attribuiscono FastRetrans a singole READ.

### Quale meccanismo si riproduce nella direzione del blocco 189?

[Ryzen mittente, ARM926 ricevente](evidence/eth06/live-92-v1/audit.json), quattro casi in ogni fase OFF, ON, OFF. Sul PC Linux 7.0.0-56-generic a 1.000 Hz, libbpf distingue ingresso e ritorno della pianificazione, armamento effettivo, riprogrammazione, scatto e ritrasmissione riuscita. Il controllo indipendente TAP verifica i due versi. Nel caso 5 senza interventi sulla coda, 42 segmenti pendenti coprono 59.744 B. SRTT 988,625 µs, scadenza a quattro tick, scatto dopo 4,782 ms. La sonda ripete i 376 B dell’intervallo relativo [65160, 65536), senza avanzamento di snd_nxt. Sul TAP il segmento ricompare dopo 4,336 ms, seguito da ACK e DSACK dopo 211,792 µs. DelayedACKLost e TCPDSACKOldSent aumentano entrambi di uno. La sequenza permette che il duplicato solleciti l’ACK.

Il controllo con ACK immediato arma a cinque tick e quello con un solo segmento a 202 tick. Nessuno dei due scatta. Il controllo con trattenimento artificiale dell’ACK è distinto. Nel caso spontaneo le ripetizioni nelle tre fasi sono 0, 1, 1. La perturbazione rimane indeterminata. Il lotto 85 non disponeva delle stesse osservazioni sul mittente. I 3.947,170 µs del blocco 189 restano compatibili con il meccanismo.

### Quanto cambia con virtio-net?

Per il verso inverso si usa il medesimo kernel ARM926 Linux 6.12.119 a 100 Hz, 256 MiB, Samba P4, fixture RAM e client Linux reale. Prima [8139cp](evidence/eth06/live-92-v1/rtl.json), poi [virtio-net](evidence/eth06/live-92-v1/virtio.json). Ciascuna NIC ha un avvio e una TAP NAPI isolati. GRO sul Ryzen attivo, MTU 1500, vhost spento. Non sono disponibili il Marvell e la sua accelerazione CESA. Nel guest manca ethtool. Ogni sessione negozia la READ richiesta. QD è la profondità massima osservata, con finestra predefinita fino a 16 MiB oppure buffer esplicito pari alla READ.

| NIC | READ MiB | QD | MiB/s | Prima consegna ms | Max fra consegne ms | Scarti RX guest |
|---|---:|---:|---:|---:|---:|---:|
| 8139cp | 8 | 1 | 10,90 | 751,31 | 937,39 | 0 |
| 8139cp | 1 | 1 | 10,37 | 93,02 | 203,92 | 0 |
| 8139cp | 1 | 16 | 10,58 | 750,60 | 317,08 | 0 |
| 8139cp | 8 | 2 | 11,04 | 1.548,03 | 857,20 | 124 |
| virtio-net | 8 | 1 | 10,51 | 816,59 | 873,15 | 0 |
| virtio-net | 1 | 1 | 10,06 | 93,59 | 195,87 | 0 |
| virtio-net | 1 | 16 | 10,12 | 305,32 | 306,38 | 0 |
| virtio-net | 8 | 2 | 10,54 | 1.633,35 | 1.476,73 | 0 |

Il dump indipendente di QEMU e gli eventi eBPF prima di GRO e in uscita sul Ryzen coincidono per 421.195 osservazioni TCP. Il confronto include ordine per verso, sequenze, lunghezze, ACK, flag, finestra e opzioni. Zero perdite della sonda. Payload TCP fino a 1.448 B. Nessun buco, sovrapposizione, SACK o DSACK per i dati del server e nessuna finestra zero del client. Nel guest RetransSegs, TCPFastRetrans, TCPLossProbes, TCPSackRecovery e TCPTimeouts rimangono invariati. Il campo TCPRACKReorder manca. I contatori di scheda con segmentazione delegata non sono un denominatore equivalente al TAP.

**Il verso opposto è diverso.** A QD16 il Ryzen ripete due intervalli da 169 B con 8139cp e uno con virtio-net dopo 13,647, 24,126 e 14,393 ms. Seguono DSACK del guest per gli stessi intervalli. In questa direzione non erano armati gli agganci ai timer. Gli scarti in RX del guest riguardano il traffico diretto ad ARM. Il campo drop di /proc/net/dev somma rx_dropped e rx_missed_errors. Con 8139cp e QD2 i 16.625 eventi in uscita dal Ryzen corrispondono a 16.501 pacchetti ricevuti più 124 scarti contabilizzati nel guest. Non si identificano i singoli ACK mancanti. La [prima esposizione 8139cp](evidence/eth06/live-92-v1/controls.json), senza dump finale a causa del parser di chiusura, conserva 17 e 207 scarti nei due casi predefiniti. È separata dal confronto completo.

**Consegna e disponibilità del core.** A QD2 entrambe le NIC completano prima la risposta 2, poi la 1. Prima della prima consegna il Ryzen ha già visto 16.777.746 B dati TCP. A QD16 con 8139cp l’ordine iniziale è 4, 7, 1. TCP resta in ordine. Il replay associa i dati alle finestre temporali fra consegne, senza assegnare i byte cifrati a una specifica READ. Il p50 delle distanze fra arrivi dati nel GET è 4,59–4,73 µs su 8139cp e 6,37–6,56 µs su virtio-net. Le attese in coda CPU di QEMU, sommate per i thread presenti a entrambi i bordi, vanno da 0,42 a 4,20 ms per GET. Non misurano il tempo bloccato, la deschedulazione del client o il costo della cifratura.

Una sola esposizione completa per cella, ordine fisso e sonde accese. Il confronto conferma che le pause possono presentarsi anche senza scarti osservati. Rimangono da distinguere il ritmo di produzione ARM, il costo crittografico e l’attesa di consegna ordinata. Un TCP libero cambierebbe la domanda e non spiegherebbe il caso B2. Le misure restano diagnostiche. [Metodo e provenienza](evidence/eth06/live-92-v1/manifest.json) · [Impronte](evidence/eth06/live-92-v1/SHA256SUMS.txt).

## Quanto conta la dimensione delle READ?

Il client Linux ha negoziato i cinque limiti richiesti e ha emesso tutte le READ della dimensione prevista, compresa la coda. Dieci GET cifrati da 49 MiB, 490 MiB complessivi, con un solo albero SMB per GET e tutti i digest corretti. Un avvio QEMU ARM926 VersatilePB con 256 MiB, 8139cp e RAID1 ext4 sintetico in RAM. Sulla derivata P4 la prova ha usato il demone ordinario `/usr/sbin/smbd`, con ammissione RAID adattata alla fixture. La configurazione è stata ripristinata.

La tabella accoppia ogni limite con i due buffer client. Con `-b` uguale alla READ massima, la profondità osservata è sempre uno. Per «pausa» si intende il massimo intervallo senza un nuovo blocco consegnato in ordine, inclusi avvio e chiusura del GET. La colonna interna esclude questi due estremi. I tempi sono millisecondi sul clock monotono del client.

| MaxReadSize KiB | READ totali | Ultima KiB | Crediti pieni per READ¹ | Picco predefinito | Pausa predefinita | Interna | Pause ≥ 500 ms | Pausa a profondità 1 | Pause ≥ 500 ms a profondità 1 |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 960 | 53 | 256 | 15 | 18 | 333,62 | 222,00 | 0 | **95,13** | 0 |
| 1.024 | 49 | 1.024 | 16 | 16 | **211,73** | 211,73 | 0 | 106,11 | 0 |
| 1.920 | 27 | 256 | 30 | 9 | 688,20 | 688,20 | 3 | 179,58 | 0 |
| 2.048 | 25 | 1.024 | 32 | 8 | 645,26 | 475,99 | 1 | 185,11 | 0 |
| 8.192 | 7 | 1.024 | 128 | 2 | 1.265,19 | 1.227,66 | 3 | 683,23 | 6 |

¹ Il sorgente client Samba 4.23.6 in `smbXcli_base.c` espone il massimo negoziato e calcola la carica ordinaria multi-credito arrotondando in alto a unità di 65.536 B. A parità di dati tutte le geometrie richiedono 784 unità teoriche. I crediti concessi dal server a ogni invio restano ignoti. Il picco misura gli intervalli fra fine della presentazione e callback di ricezione, con l'estremo finale escluso. Le READ pendenti presso il client possono essere ancora in coda prima del filo.

- 960 e 1.920 KiB hanno un picco di **16,875 MiB** in attesa, contro 16 MiB per i tre tagli binari. Arrotondare per difetto il rapporto tra buffer e richiesta avrebbe sottostimato entrambe le profondità.
- A 960 KiB il massimo predefinito è l'attesa della prima consegna. A 2 MiB accade lo stesso per l'unica pausa oltre mezzo secondo. A 1.920 KiB la pausa maggiore si verifica fra due consegne. In 13 casi su 27 il callback precede quello di almeno una READ di offset inferiore. L'ordine sul filo resta ignoto.
- A profondità uno i vantaggi osservati dei tagli da 960 e 1.920 KiB sui binari vicini sono 10,98 e 5,54 ms. Un solo GET per combinazione, prima i limiti 8.192, 960, 1.920, 1.024 e 2.048 KiB con buffer predefinito, poi ordine inverso a profondità uno. Durate 4,104–4,297 s. Una differenza di pochi millisecondi richiede conferma. La misura riguarda questo client Linux e questa emulazione.
- Nel [confronto fisico 81d](eth06.md#una-o-due-read-in-volo-cambiano-il-ritmo-delle-consegne) ridurre la profondità migliora la regolarità anche con ritrasmissioni salite da 14 a 33 e zero RTO. Variare solo il limite del server modifica anche il numero di richieste pendenti. Per separare i due effetti confrontare prima a profondità uno, poi con il buffer predefinito.

[Trace delle richieste](evidence/eth06/f6-86-v1/smb.json) · [Tempi, riordino, banda minima e profondità](evidence/eth06/f6-86-v1/smb-report.json)

## Quali copie e operazioni rimangono in S1 Direct?

**L'allineamento del payload a 120 KiB lascia due lotti finali corti.** Il messaggio ha 80 B aggiuntivi. `ccm_mac` antepone 64 B e `ccm_stream` riserva un blocco di 16 B. Per questi messaggi allineati a 16 B i due conteggi sono gli arrotondamenti superiori di `(payload + 144) / 122880` e `(payload + 96) / 122880`. Con 960 o 1.920 KiB rimangono esattamente **144 B e 96 B**. La coda dell'oggetto da 49 MiB richiede un'ulteriore READ da 256 KiB in entrambi i casi.

Abbiamo ricostruito la [raccolta diretta](https://github.com/LoreXaI/Revival-OS/tree/8e920262bdea2741f33c2f7590527715ea192e88/tools/kirkwood-sim/qk01/mem02/samba/direct) e il riuso per fase MEM-03, verificando l'identità di `tx.c` con la copia locale della candidata. Il banco S1 controlla risultato e tag con vettori di riferimento per ciascuna lunghezza. L'esecuzione di singoli binari ARM926 con Nettle coincide con quella nativa. Il ramo AF_ALG su PC con AES-NI conferma le dimensioni, le copie e le chiamate sul percorso riuscito. I totali seguenti sommano questi riscontri per le lunghezze realmente richieste nei due profili del guest.

| Limite KiB | Raccolta residua B | CBC | ECB | accept | Chiamate S1¹ | Frammenti SRAM ipotetici² |
|---:|---:|---:|---:|---:|---:|---:|
| 960 | 6.509.248 | 471 | 471 | 106 | 2.520 | 53.626 |
| 1.024 | 6.017.984 | 441 | 441 | 98 | 2.352 | 53.606 |
| 1.920 | 3.316.032 | 445 | 445 | 54 | 2.104 | 53.574 |
| 2.048 | 3.070.400 | 441 | 441 | 50 | 2.064 | 53.558 |
| 8.192 | 859.712 | 423 | 423 | 14 | 1.776 | 53.534 |

¹ Per READ si contano sei chiamate di preparazione, due accept e quattro close. Ogni lotto aggiunge un invio e una ricezione. Il primo lotto CBC raccoglie 122.816 B dal messaggio. I successivi possono leggere direttamente dal vettore del payload nelle condizioni di `ccm_mac`. Rimangono il passaggio in sede su tutto il messaggio, la generazione dei contatori e la pulizia dello spazio di lavoro. La raccolta contabilizzata è solo una delle copie. Nessuna equivalenza con byte DRAM, cache miss o tempo CPU.

² Con [SRAM Kirkwood da 2.048 B](https://github.com/gregkh/linux/blob/v6.12.119/arch/arm/boot/dts/marvell/kirkwood.dtsi#L262) e [128 B riservati](https://github.com/gregkh/linux/blob/v6.12.119/drivers/crypto/marvell/cesa/cesa.h#L196), il modello usa 1.920 **byte** per passo, 64 passi per lotto pieno. Assume nessuna ulteriore divisione delle richieste al passaggio nel kernel. I conteggi sul motore, i tempi di attesa, gli IRQ e la CPU restano da misurare per i nuovi tagli. Il 6.12.119 del guest 8139cp non emula il motore Marvell.

Il [controllo fisico BUS-01](evidence/qk01/bus-v1/pairs.json) offre un costo storico su H3 per lo stesso messaggio da 8 MiB + 80 B con lotti da 120 KiB. La mediana di tre preparazioni Marvell isolate è 599,44 ms con 226,82 ms di CPU del thread. In presenza di una copia da 32 MiB i tempi passano a 691,84 e 228,67 ms. Con 512 MiB passano a 812,06 e 231,42 ms. In tutti e nove i casi il contatore globale IRQ 37 cresce di 138. L'aumento della durata supera quello della CPU del thread. La misura include l'intera preparazione senza invio sulla rete. Dividerla per 138 e applicarla ai lotti corti confonderebbe il tempo del motore con copie, attesa, chiamate e lavoro del thread.

Il controllo storico su H3 con 8 MiB conferma 423 + 423 operazioni Marvell e 859.712 B di raccolta in Direct. Nelle [sei coppie su H3](eth06.md#sei-coppie-stock-e-direct-su-h3) Direct risparmia il 6,83% della CPU del worker, mentre la CPU globale per MiB aumenta dello 0,88%. Il riferimento riguarda il passaggio da stock a Direct. Il risparmio sulle copie e il tempo risparmiato nel worker descrivono in parte lo stesso lavoro.

Con 1 e 2 MiB il **numero di lotti è identico** su questo file. A 2 MiB si evitano 2.947.584 B di raccolta e 288 chiamate rispetto a 1 MiB. A 960 KiB si aggiungono 491.264 B e 168 chiamate rispetto a 1 MiB. A 1.920 KiB si aggiungono 245.632 B e 40 chiamate rispetto a 2 MiB. Questi costi spiegano perché conviene conservare il taglio da 2 MiB fra le alternative.

[Fixture ARM](evidence/eth06/f6-86-v1/s1-arm.csv) · [AF_ALG sul PC](evidence/eth06/f6-86-v1/s1-host.csv) · [Costi per GET](evidence/eth06/f6-86-v1/batches.json) · [1.440 scenari di consegna](evidence/eth06/f6-86-v1/services.json)

La griglia comprende dieci limiti, oggetti da 49 e 4.097 MiB, quattro velocità, gruppi di 1, 2 o 4 READ pubblicate insieme, tre costi fissi e due ipotesi di pausa iniziale. Il gruppo di pubblicazione è distinto dalla profondità. La copia lunga fisica rimane incompleta sotto SD1. La griglia non sostituisce il suo digest.

## Quale lotto interno conviene a S1 Direct?

**Provare il primo CBC multivettore a 120 KiB sullo stesso limite READ. Poi confrontare 132 KiB fissi.** Il primo intervento isola una raccolta evitabile in Samba. Il secondo riduce anche le operazioni, con più lavoro per singola richiesta nel kernel. Conservare una terza variante a 128 KiB per il confronto con READ da 8 MiB. L'ordine indica quali ipotesi verificare. Le misure CPU sul PC e le simulazioni non eleggono un vincitore su Kirkwood.

Il [dossier del backend](https://github.com/LoreXaI/Revival-OS/blob/138d4fc84636ec1a53ae347e3f36a475d4835ae0/docs/evidence/v1.91-rc1/smb-close-backend.md) colloca il vecchio limite di 131.072 B nell'adattatore. Il percorso incrementale aveva superato la prova offline a 128 KiB. Sul Marvell il precedente riguarda 32 e 120 KiB. Il lotto 87 riparte dal sorgente Direct con riuso dei socket per fase. Il suo limite di ammissione per i piccoli messaggi resta indipendente dalla dimensione del lotto. Le varianti si applicano solo nella fixture.

### Che cosa cambia nel messaggio?

Per una READ intera di P byte nelle taglie considerate, il messaggio ha P + 80 B. La fase CBC elabora P + 144 B col prefisso di 64 B, quella ECB genera P + 96 B di blocchi contando il blocco iniziale di 16 B. I lotti non cambiano la dimensione richiesta dal client, i crediti, il tag o il momento di pubblicazione del messaggio.

- **Direct** raccoglie nel primo CBC due intestazioni e parte del payload. A 120 KiB sono 80 + 122.736 B. Il resto usa il payload direttamente nelle condizioni già qualificate.
- **split144** raccoglie le sole intestazioni. Il CBC prosegue dalla catena corrente sul primo byte del payload con lotti pieni. Con 128 KiB e 1 MiB di dati usa 1 + 8 CBC. L'ECB resta a 8 lotti pieni più 96 B.
- **iov** passa a un unico `sendmsg` quattro vettori di 64, 64, 16 e lotto meno 144 B. Evita anche la raccolta delle intestazioni. L'ECB rimane contiguo. Il risultato torna nello spazio privato e i vettori restano stabili durante l'uso.
- **first128** usa i quattro vettori e amplia solo il primo CBC a 131.216 B e il primo ECB a 131.168 B. Poi usa 128 KiB in entrambe le fasi. Su 1 MiB il profilo consuma esattamente 8 + 8 lotti senza ripetere il costo di una pagina parziale a ogni invio.

| Lotto fisso in byte | READ 256 KiB | 1 MiB | 2 MiB | 8 MiB | Workspace in B |
|---|---:|---:|---:|---:|---:|
| 122.880 | 3 + 3 | 9 + 9 | 18 + 18 | 69 + 69 | 122.912 |
| 130.560 | 3 + 3 | 9 + 9 | 17 + 17 | 65 + 65 | 130.592 |
| 131.040 | 3 + 3 | 9 + 9 | 17 + 17 | 65 + 65 | 131.072 |
| 131.072 | 3 + 3 | 9 + 9 | 17 + 17 | 65 + 65 | 131.104 |
| 131.216 | 2 + 2 | 8 + 8 | 16 + 16 | 64 + 64 | 131.248 |
| 135.168 | 2 + 2 | 8 + 8 | 16 + 16 | 63 + 63 | 135.200 |

La tabella conta CBC + ECB per READ completa con Direct o iov. La [scansione di 769 larghezze per READ](evidence/eth06/s1-87-v1/layouts.json) da 120 a 132 KiB a passi di 16 B minimizza prima le richieste, poi le pagine di ingresso cumulative. A 8 MiB il primo minimo congiunto è 135.120 B. 132 KiB lo raggiunge ed è multiplo di pagina. 130.560 B corrispondono a 68 porzioni SRAM esatte e 131.040 B lasciano 32 B per catena e tag entro 128 KiB di workspace. Sono controlli di sensibilità.

### Quanta copia rimane sul percorso reale?

| 49 MiB, READ 1 MiB | Raccolta Samba in B | CBC + ECB | Chiamate¹ | Pagine TX | Nodi RX | Porzioni SRAM |
|---|---:|---:|---:|---:|---:|---:|
| Direct 120 KiB | 6.017.984 | 441 + 441 | 2.352 | 25.186 | 1.764 | 53.606 |
| split144 a 128 KiB | 3.920 | 441 + 441 | 2.352 | 25.186 | 1.666–2.450 | 54.194 |
| iov 120 KiB | 0 | 441 + 441 | 2.352 | 25.186 | 1.764 | 53.606 |
| iov 128 KiB + 144 B fissi | 0 | 392 + 392 | 2.156 | 25.774 | 2.254–2.352 | 53.998 |
| iov 132 KiB | 0 | 392 + 392 | 2.156 | 25.186 | 2.254 | 53.998 |
| first128 | 0 | 392 + 392 | 2.156 | 25.186 | 1.666–2.352 | 54.096 |

¹ Stessa contabilità del riferimento sopra. TX e RX nella tabella indicano ingresso e uscita di AF_ALG. Pagine e nodi sono cumulativi. Gli estremi usano un unico allineamento di uscita per la sequenza, senza sommare estremi incompatibili.

**La copia interna vale 102.772.208 B per tutti e sei i casi.** In [Linux 6.12.119](https://github.com/gregkh/linux/blob/v6.12.119/crypto/af_alg.c#L969-L1056) ogni invio completo a coda vuota alloca pagine e vi copia i dati. Con iov 120 il modello conserva 25.186 chiamate a `memcpy_from_msg`, ma i tratti di memoria utente salgono da 25.186 a 25.333 per le tre frontiere aggiuntive nella prima pagina di ogni READ. Restano anche XOR in sede, generazione dei contatori e azzeramento del workspace. In [uscita](https://github.com/gregkh/linux/blob/v6.12.119/crypto/af_alg.c#L1192-L1250) il kernel vincola le pagine del buffer di destinazione con `extract_iter_to_sg`.

In [MEM-02](evidence/qk01/mem-v1/geometry.json) il payload inizia a 56 modulo 64 in 7/7 campioni. Dopo il primo lotto Direct a 120 KiB o iov a 132 KiB la sorgente torna a 40. Con split144 a 128 KiB o first128 rimane a 56. Il passo fisso di 131.216 B la fa ruotare di 16. Questi residui non indicano la posizione entro pagina di `blocks`. I [controlli di copia](evidence/qk01/mem-v1/lines.json) a 4.096 B e offset 0→0 costano 8,00–8,09 µs di CPU per accesso su area estesa e 1,99 µs in riuso. Riguardano la libc. Mancano tempi equivalenti di copia dal processo al kernel e di manutenzione cache. Il replay mantiene separati i 409 lotti pieni della vecchia raccolta già evitata da Direct.

### Capienza del figlio, DMA e interrupt

Il [riscontro H3](evidence/eth06/s1-87-v1/h3.json) verifica le 12 sorgenti del manifesto storico, il DTB e le impronte di tre moduli nell'immagine P4. Il modulo skcipher aggiuntivo è presente anche se la configurazione base non lo seleziona. I simboli dei due default in vmlinux valgono entrambi 180.224 B, pari a 44 pagine da 4 KiB. Sul banco verificare entrambi i valori effettivi sul **socket figlio** per fase, il provider CBC ed ECB e le lunghezze restituite. Un bind generico riuscito non identifica il motore.

| Lotto pieno | Pagine ingresso | Pagine uscita | Nodi uscita | Descrittori TDMA | Oggetti DMA utili in B |
|---|---:|---:|---:|---:|---:|
| 120 KiB | 30 | 30–31 | 2 | 313–315 | 18.208–18.272 |
| 128 KiB | 32 | 32–33 | 2–3 | 335–338 | 19.552–19.648 |
| 128 KiB + 144 B | 33 | 33–34 | 3 | 336–340 | 19.584–19.712 |
| 132 KiB | 33 | 33–34 | 3 | 345–348 | 20.128–20.224 |

Ogni nodo RX copre al massimo 16 pagine. Per iniziare un altro nodo deve rimanere almeno una pagina di quota. Con 32 pagine di quota e 128 KiB esatti il modello richiede una divisione interna per 4.095 posizioni su 4.096. Con 33 pagine di quota tutte le posizioni provate consentono la richiesta intera per tutti i lotti. Si addebitano i byte estratti anche quando si toccano 34 pagine. Un solo `recv` non garantisce una singola richiesta al motore.

Il [driver](https://github.com/gregkh/linux/blob/v6.12.119/drivers/crypto/marvell/cesa/cipher.c#L315-L393) mappa due liste distinte per richiesta con i relativi unmap. A 1 MiB iov 132 porta i mapping cumulativi da 1.764 a 1.568. I dati utili trasferiti dal TDMA in entrambi i sensi restano 205.544.416 B, esclusi contesti, descrittori e cache. Con N byte e q = arrotondamento per eccesso di N/1.920, ogni verso si divide ai confini di SRAM e pagina, contando le coincidenze una volta. Si aggiungono 2q + 1 descrittori di controllo. Gli oggetti nominali occupano 32 B per descrittore più 128 B per porzione. Il modello assume SG senza fusione, DMA diretto e una richiesta sincrona per invio. Non sommare i picchi di CBC ed ECB o contare due volte il workspace vincolato.

Su ARM non coerente si aggiungono pulizia della sorgente, invalidazione della destinazione e sincronizzazione al rilascio. Il [percorso L2 Feroceon](https://github.com/gregkh/linux/blob/v6.12.119/arch/arm/mm/cache-feroceon-l2.c#L83-L215) tratta a parte le linee parziali e limita a 1.024 B i gruppi entro pagina. A 120 KiB allineati, con L2 write-back, si modellano 120 intervalli di pulizia e 240 di invalidazione. L'interrupt di fine catena è distinto dalle porzioni SRAM. Il delta storico di 138 IRQ su 8 MiB è compatibile con 69 + 69 richieste. I 63 + 63 a 132 KiB restano un'ipotesi sui completamenti. Servono contatori reali per assegnare IRQ, sincronizzazioni e tempo CPU.

### Quale percorso conserva le garanzie?

La [fixture riproducibile](https://github.com/LoreXaI/Revival-OS/blob/d50332f323bd3ad133a4b836c3057dd5ee07b029/tools/kirkwood-sim/qk01/eth06/s1lab/README.md) verifica 19 profili × 4 taglie, **76/76** per percorso, testo cifrato completo e tag contro il riferimento CCM. Nettle nativo e ARM926 concordano. AF_ALG AES-NI nativo e binario ARM sotto QEMU user concordano usando entrambi il kernel del PC. Il guest completo di riferimento non espone il percorso skcipher richiesto. I precedenti GET ARM926 misurano il servizio standard. Nessuna delle nuove varianti ha servito un GET sul Marvell.

- A 256 KiB si controllano anche decifratura e rifiuto di alterazioni a nonce, AAD, testo cifrato e tag. Per profilo si verificano due vettori noti, tre code non allineate, 19 rifiuti, un messaggio piccolo e sette interruzioni. Anche revoca e pubblicazione concorrente sono esercitate una volta per modalità.
- [Errori dei socket](evidence/eth06/s1-87-v1/ops-faults.csv) e [57 prove di pressione e interruzione](evidence/eth06/s1-87-v1/pressure.csv) coprono le due accept, 38 interruzioni simulate su send o recv e 19 invii realmente corti con buffer ridotto a 8.192 B. Dopo il primo invio tentato, errore, interruzione o risultato corto ritirano il messaggio. Nessun nuovo invio dello stesso messaggio. Prima dell'invio, un rifiuto sicuro lascia i vettori intatti. Il ramo di delega a GnuTLS è verificato sul sorgente del ponte. Restano da provare il ripiego dal servizio reale e la pressione sulle allocazioni del target.
- [912 rilevazioni](evidence/eth06/s1-87-v1/elapsed.csv) su PC Linux 7.0.0-56, thread vincolato a una CPU. Sei giri per ingresso a offset 0 e 56 nella pagina, tre rotazioni e ordine inverso. Clock monotono e CPU del thread delimitano `tx_read`. Verifica del risultato dopo il cronometro. La [riduzione appaiata](evidence/eth06/s1-87-v1/cpu.json) confronta stesso giro, READ e offset. Il conteggio dei segni assegna uguale peso alle celle. Non indica significatività o tempo sul NAS.

| Differenza di CPU del primo rispetto al secondo | Primo più veloce | Mediana a 8 MiB, offset 0 | Mediana a 8 MiB, offset 56 |
|---|---:|---:|---:|
| iov 120 − Direct 120 | 24/48 | +74,3 µs | −54,0 µs |
| iov 132 − iov 120 | 27/48 | +80,2 µs | +31,5 µs |
| first128 − iov 132 | 30/48 | −109,5 µs | −23,5 µs |

A 8 MiB first128 precede iov 132 in 11/12 confronti CPU, a 1 MiB in 5/12. Sui 49 MiB con READ da 8 MiB, iov 132 richiede 772 operazioni contro 784 di first128 e 846 di Direct 120. Il minimo numero di operazioni non coincide sempre col minor tempo CPU. First128 risparmia 3.952 B di workspace rispetto a iov 132, richiede la stessa quota prudente di 33 pagine e dipende maggiormente dalla posizione di uscita.

### Quali alternative offre Linux?

Il [riesame indipendente delle fonti e della graduatoria](https://github.com/LoreXaI/Revival-OS/blob/d50332f323bd3ad133a4b836c3057dd5ee07b029/tools/kirkwood-sim/qk01/eth06/s1lab/AF-ALG.md) distingue la [conversione a MSG_SPLICE_PAGES](https://github.com/torvalds/linux/commit/bf63e250c4b1f21696599e0ab7117f4429dcbdc0) dalla [successiva rimozione dell'ingresso senza copia](https://github.com/torvalds/linux/commit/ffdd2bc378953b525aca61902534e753f1f8e734) per skcipher e AEAD, recepita in [6.12.96](https://cdn.kernel.org/pub/linux/kernel/v6.x/ChangeLog-6.12.96). Stabilità e proprietà delle pagine condivise, modifiche concorrenti e complessità di mantenimento motivano il cambiamento. La sequenza vmsplice e splice conserva la copia interna su H3. Evitare di reintrodurre il percorso storico. Una proposta successiva richiederebbe memoria a proprietà esclusiva, durata garantita, revoca, contabilità e prove su interruzioni e pressione.

**Rischio futuro separato.** La [restrizione dei provider AF_ALG](https://github.com/torvalds/linux/commit/7524070f26d8d347c26787dc297fb844baa26abf) nelle versioni successive può impedire il bind al CESA Marvell. Prima di migrare, verificare entrambe le selezioni esplicite, le prestazioni del percorso software e il comportamento del servizio quando il provider manca. La [documentazione Linux](https://docs.kernel.org/crypto/userspace-if.html) segnala la deprecazione. Sul trasporto, il sendfile ordinario di Samba non copre il messaggio cifrato e [MSG_ZEROCOPY TCP](https://docs.kernel.org/networking/msg_zerocopy.html) aggiunge vincoli di restituzione dei buffer. Nessuna di queste strade elimina la copia in ingresso ad AF_ALG su H3.

## Come verificare gli arresti della copia Windows da 4 GB?

**L'obiettivo F3.4 resta la continuità del singolo trasferimento che cominciava a fermarsi a intermittenza da circa metà file.** L'offset originale è sconosciuto. La metà di 4 GB decimali è diversa da 2 GiB. La replica prevista usa Linux. I [GET fisici interrotti sotto SD1](eth06.md#copia-lunga-dal-raid-fisico-al-client-linux) documentano veti dell'osservatore. Il prefisso da 3.520 MiB attraversa 2 GiB. Manca un GET completo e verificato da 4.097 MiB. Le pause di consegna fra READ, il mancato avanzamento su disco e il guasto riportato dall'utente richiedono riscontri distinti.

Con READ di 1 MiB sul file lungo, iov 132 porta le chiamate previste da 196.656 a 180.268 ed evita 503.177.152 B di raccolta in Samba. Restano 8.593.015.024 B copiati in AF_ALG. Per il [modello di continuità](evidence/eth06/s1-87-v1/continuity.json) si è usato il riduttore della copia lunga con una sola READ in volo e consegna alla fine del messaggio. I 1.824 scenari coprono 19 profili, quattro limiti, 4/8/12/16 MiB/s e file da 49 e 4.097 MiB. Il controllo neutro esclude i costi marginali. La sensibilità ipotizza 2 ns per byte raccolto, 25 µs per richiesta e 50 ns per descrittore a fase di uscita 16. Solo sul file lungo si confrontano anche una quota CPU del 75% per il lavoro marginale con attesa di 100 ms alla prima READ oltre 2 GiB e un controllo separato con arresto iniettato di 5 s. Questi prezzi e arresti sono sintetici.

| READ | Massimo senza consegna nei 19 profili, ms | p99 iov 132, ms | Minimi 1 s e 5 s iov 132, MiB/s |
|---|---:|---:|---:|
| 256 KiB | 121,057–121,473 | 21,057 | 10,5 e 11,6 |
| 1 MiB | 184,227–184,644 | 84,227 | 10,0 e 11,6 |
| 2 MiB | 268,454–268,912 | 168,454 | 10,0 e 11,6 |
| 8 MiB | 773,747–774,462 | 673,747 | 8,0 e 11,2 |

Qui la base è 12 MiB/s con quota e attesa condivise. Il lotto interno sposta il massimo di meno di 1 ms entro ciascuna READ. La granularità di consegna domina **sotto queste ipotesi**. A 8 MiB la metrica di recupero non osserva due secondi consecutivi al 90% della base per iov 132. La pubblicazione a blocchi può da sola impedire di soddisfare il criterio. Servono anche i tempi di ricezione e scrittura del client.

Per la verifica Linux mantenere sorgente realmente allocata, un solo GET, SD1 coerente durante tutta la copia, stessa cifratura e digest completo. Registrare primo arresto per byte e tempo, attraversamenti di 2.000.000.000 B, 2 e 4 GiB, tempo di prima consegna, minimi, p99, massimo e recupero. Separare submit, ricezione, consegna ordinata, flush, controllo d'integrità e rientro. Confrontare prima a profondità osservata invariata, poi col client predefinito. Il [caso SMB e HTTPS su due porte](eth06.md#smb-e-https-procedono-insieme-sulle-due-porte-fisiche) e il caso DLNA durante completamento aMule restano controlli per la convivenza sul core condiviso. La quota sintetica non predice la CPU dei servizi, la contesa del RAID o il comportamento del lettore video. Nessuna diagnosi di overflow o di causa Windows da questi dati.

## Perché il mittente può sondare dopo circa 4 ms?

**Una coda di 376 B non implica che rimanga un solo segmento senza riscontro.** Nella finestra 7 il PC invia al NAS. L'ultimo ACK visibile prima della replica copre i primi 5.792 B del blocco da 65.536 B. Restano 59.744 B, esattamente 41 × 1.448 + 376, cioè 42 segmenti nella geometria osservata. Il numero effettivo in `packets_out` quando il mittente arma il timer resta ignoto.

### Quale kernel decide?

Il [riscontro del PC](evidence/eth06/f6-86-v1/pc.json) incrocia nove registrazioni del journal sullo stesso avvio, l'orologio monotono, i metadati del reperto, i pacchetti e gli header. Indica Ubuntu 7.0.0-56-generic, 7.0.0-56.56, base dichiarata 7.0.14, HZ 1.000, timer ad alta risoluzione e tick da 1 ms. Il manifesto originale del traffico non certifica direttamente il kernel del PC. Gli header installati dichiarano le due funzioni, il minimo di 2.000 µs e il minimo RTO ordinario di HZ/5. Manca il corpo di `tcp_output.c` della build Ubuntu fra le fonti leggibili offline. La [lettura successiva](evidence/eth06/f6-86-v1/pc-after.json) dà early_retrans 3, SACK e DSACK abilitati e RTO minimo di 200 ms. La configurazione al trasferimento può differire.

| TCP_INFO sul PC | Prima | Dopo |
|---|---:|---:|
| SRTT µs | 120 | 571 |
| RTO µs | 205.000 | 201.000 |
| Segmenti senza ACK | 0 | 0 |
| Finestra di congestione in segmenti | 10 | 97 |

Nella [versione Linux 6.12.119 verificata](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp_output.c#L2883-L3014) `tcp_schedule_loss_probe` richiede fra l'altro SACK, pacchetti pendenti, early_retrans 3 o 4 e stato Open o CWR. Con SRTT disponibile la base è il doppio dell'SRTT. Per un solo pacchetto pendente aggiunge il minimo RTO per tollerare il delayed ACK. Per più pacchetti aggiunge 2 ms. Converte in jiffies e considera l'eventuale scadenza RTO positiva più vicina. Senza campione RTT usa il tempo iniziale. Un ACK intermedio può cambiare il timer. [RACK-TLP](https://www.rfc-editor.org/rfc/rfc8985.html#section-7) cerca di ottenere un riscontro prima del timeout di ritrasmissione.

Applicando per esempio il ramo multiplo ai due SRTT di bordo si ottengono 2,240 e 3,142 ms, arrotondabili a 3 e 4 tick a 1.000 Hz. Sono esempi. Non delimitano il tempo effettivo del blocco. `tcp_send_loss_probe` può inviare dati nuovi oppure, se le condizioni lo consentono, ritrasmettere il segmento finale isolandolo anche da una trasmissione aggregata. Il contatore delle sonde da solo non distingue i due casi.

### Quale evento ha fatto partire l'ACK?

[Traccia del blocco 189](evidence/eth06/f6-86-v1/block189.json) su un solo orologio del NAS. Origine alla prima coda da 376 B vista prima di GRO. Il driver registra le trasmissioni prima dell'uscita sul filo.

| Tempo relativo µs | Evento |
|---:|---|
| −379,515 | Ultimo ACK parziale visibile |
| 0 | Prima coda PSH + ACK |
| 50,935 | Fine del poll della prima coda |
| 3.947,170 | Stesso intervallo di 376 B nuovamente in RX |
| 3.992,275 | Primo ACK che completa il blocco |
| 4.004,815 | Fine del poll della replica |

I **45,105 µs** fra seconda ricezione e ACK sono compatibili con una reazione al duplicato. La distanza fra i due arrivi include il percorso di rete ed è distinta dal timer del PC. I 1.004 ACK del driver coincidono numericamente con gli ingressi del socket PC e le uscite del socket NAS. Su 512 primi ACK che coprono un blocco, 508 cadono fuori dai poll, tre nel poll della prima coda, uno solo nel poll successivo che contiene il duplicato. In 80 blocchi l'avanzamento è esattamente 59.744 B. Negli altri 511 blocchi il massimo ritardo è 3.549,920 µs. La geometria frequente non basta a spiegare l'evento.

| Delta ricevitore NAS | Finestra 7 | Otto finestre RX ammesse |
|---|---:|---:|
| DelayedACKLost | 1 | 66 |
| TCPDSACKOldSent | 1 | 66 |
| TCPDSACKOfoSent | 0 | 0 |
| DelayedACKs | 34 | 194 |
| DelayedACKLocked | 0 | 0 |

I [delta](evidence/eth06/f6-86-v1/ack-counters.json) sono globali al namespace, incluso il controllo. Due socket contemporanei condividono la stessa lettura, conteggiata una volta. Sul PC si osservano 66 sonde, zero TCPFastRetrans e zero TCPTimeouts, con 66 ritrasmissioni sui socket per 24.816 B e 66 DSACK. Solo la finestra 7 permette di associare una singola ritrasmissione da 376 B all'unico DSACK e all'aumento unitario delle sonde. Nei grezzi rintracciati manca una cattura del PC con i byte delle opzioni. F2.5 non registra i blocchi SACK. La corrispondenza temporale e numerica sostiene la spiegazione, senza identificare direttamente il timer, la chiamata o l'opzione di quell'ACK fisico.

Sul [ricevitore Linux](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp_input.c#L5374-L5386) il percorso di un segmento già coperto in `tcp_data_queue` incrementa DelayedACKLost, prepara il DSACK, entra nel percorso di ACK rapido e richiede il riscontro. `__tcp_ack_snd_check` può ancora rinviare la trasmissione. [tcp_send_dupack](https://github.com/gregkh/linux/blob/v6.12.119/net/ipv4/tcp_input.c#L4758) è un percorso distinto con invio diretto. Il nome DelayedACKLost non prova la perdita di un ACK sul filo. Lo zero di DelayedACKLocked riguarda il timer e non esclude altri rinvii. Il [DSACK](https://www.rfc-editor.org/rfc/rfc2883.html) conferma dati duplicati al ricevitore.

### Lo stack originale genera la replica da solo?

**Sì, in uno degli otto casi ARM926.** Due guest Linux 6.12.119 collegati da un ponte locale inoltrano ogni trama una volta, senza introdurre duplicati, scarti o ritardi programmati. Nel [caso 1](evidence/eth06/f6-86-v1/native.json), dopo aver drenato il prefisso di 5.792 B, il lettore aspetta il primo ACK cumulativo. Il mittente osserva subito dopo l'invio 42 segmenti pendenti, SRTT 2.250 µs e RTO 210 ms. Nessun ACK intermedio. La replica autonoma dei byte da 65.160 incluso a 65.536 escluso arriva 12,502175 ms dopo la prima coda. Il primo ACK che copre il blocco segue dopo 539,375 µs e contiene il DSACK di quell'intervallo. Il mittente conta una Loss Probe, 376 B ritrasmessi, zero timeout e zero fast retransmit. Il ricevitore conta un duplicato vecchio.

Il guest ha HZ 100. Un termine nominale di 6,5 ms si arrotonda a un tick da 10 ms. I tempi osservati dal ponte risentono anche dell'emulazione e della fase del timer. Nel caso 5 con lettore ancora in attesa, stato diverso e osservatore aggiuntivo, arrivano ACK intermedi fino a 65.160 B, segue un ACK ritardato dopo circa 43,6 ms e non compare una replica. L'ACK intermedio può lasciare un solo segmento pendente e cambiare il ramo temporale. Il confronto non isola la causa di quell'ACK.

Il [controllo precedente con duplicazione esplicita](evidence/eth06/f6-86-v1/guest.json) conserva 16 casi ammessi su 18. Nei casi 3 e 9 i cinque delta del ricevitore coincidono ma l'ordine fra ACK e duplicato cambia. Gli [scarti e le versioni precedenti](evidence/eth06/f6-86-v1/guest-history.json) restano distinti. I soli contatori non risolvono la causalità.

## Che cosa spiegano GRO, NAPI e il carico?

Il poll che riceve la prima coda termina ben prima della replica. Nella finestra 7 il massimo osservato è 38 su 64. Il budget esaurito non trova riscontro in quella traccia. Mancano il raggruppamento alla consegna, il momento in cui TCP aggiorna la finestra, l'occupazione del socket, il rilascio del lettore e la scadenza dell'ACK. Un ACK intermedio può dipendere da avanzamento rispetto all'MSS, credito della finestra, modalità rapida, aggregazione, lettura e rinvio nel backlog. Il punto prima di GRO non distingue queste cause.

Dai bordi `snmp/netstat/snmp`, ipotizzando contatori monotoni e letture coerenti, la [stima retrospettiva](evidence/eth06/f6-86-v1/envelope.json) per la finestra 7 è 24.113 unità ECN divise per 2.612–2.620 ingressi IPv4, pari a **9,203–9,232**. Il numeratore supera di 560 i segmenti dati del socket. Il traffico di controllo impedisce l'attribuzione al flusso. Il rapporto storico HW1 di 13,70 con un flusso e 9,97 con quattro rimane separato. Il valore per flusso F5 resta mancante.

La [serie storica](evidence/eth06/f6-86-v1/history.json) distingue domanda imposta e libera, sempre dal punto di vista del NAS.

- In RX cadenzato le due serie F1 riportano ciascuna 43 repliche e 43 DSACK. I primi undici flussi RX del turno 83 danno 46 repliche e la coppia a 8 + 8 MiB/s del turno 84 ne dà sette. I byte sono compatibili con sole code da 376 B.
- A domanda libera cinque dei sei flussi RX del turno 84 non sono spiegabili neppure con una combinazione delle sole lunghezze 376 e 1.448 B. Nel doppio da 256 MiB per porta ci sono 616 repliche e 616 DSACK contro 81 repliche complessive nei singoli. La spiegazione del blocco 189 non si trasferisce a queste geometrie.
- Nelle finestre TX ammesse del turno 85 si contano 271 ritrasmissioni, zero DSACK e zero RTO. Sul NAS le somme globali sono 264 TCPFastRetrans e sette TCPLossProbes. I contatori di riordino al peer richiedono un'analisi distinta. I ritardi di 201,706 e 185,532 ms sono esclusioni diagnostiche. Nel secondo caso il ritardo era quasi tutto presente alla fine della send precedente e l'altro socket arrivava a 11,341 ms. Una sospensione uniforme del core è poco convincente. Restano aperti coda del socket, attesa nella send, disponibilità del thread e riscontri del peer.

## Dove si spende il tempo del singolo core?

Le [misure 84a e la ricostruzione delle copie](evidence/eth06/f6-86-v1/cross.json) confrontano 512 MiB complessivi, due prove singole in sequenza con le due porte contemporanee. La CPU dei processi di test comprende anche la verifica dei dati. I segmenti TCP comprendono le repliche.

| Direzione | CPU singoli µs/segmento | CPU contemporanei µs/segmento | Differenza di tempo trascorso | Differenza CPU dei processi NAS |
|---|---:|---:|---:|---:|
| TX | 2,568 | 5,214 | −1.213 ms | +984 ms |
| RX | 17,448 | 17,615 | −275 ms | +62 ms |

- In doppia ricezione 372.705 segmenti divisi per 30.444 incrementi globali di softnet danno 12,242. Un punto percentuale di core a durata invariata corrisponde a 197,5 ns per segmento oppure 2,418 µs per ingresso softnet. Sono due denominatori dello stesso costo. Il rapporto non misura GRO.
- MEM-02, MTU 1.500 e refill riuscito. Per trama valida H3 mappa e smappa un intervallo da 1.536 B e azzera 180 B di metadati. Il percorso ricostruito non copia il payload prima di GRO. Il driver sostiene comunque il costo per descrittore. Su TX il limite ideale di riuso del mapping può passare da 61 a 17 mappature per 64 KiB con campate allineate da 4 KiB e TSO 32. Rimangono 107 descrittori e occorre garantire la durata di possesso fino all'ultimo completamento.
- MEM-03 distingue chiamate, attese e tempo CPU. Il riuso del socket per fase rimane il confronto applicabile a S1. Gli esiti RAID, biofill, DMAengine e polling di parità non si trasferiscono al worker SMB. La [chiusura MEM-03](mem03-close.md) resta invariata.
- Nel [caso 84c](evidence/eth06/mixed84-v1/mixed.json) HTTPS da 4 MiB su GE1 è contenuto in un intervallo PC di 2,083 s dentro i 3,071 s fra prima e ultima consegna SMB da 49 MiB su GE0. Il 67,8% descrive la sovrapposizione temporale. Non conosciamo né il tempo di esecuzione simultanea dei servizi né la penalità rispetto a un controllo isolato. La contesa fra NFS e SMB e il caso DLNA con aMule rimangono profili distinti.

### Quanto è affidabile il simulatore?

La [simulazione di IRQ e NAPI](evidence/eth06/f6-86-v1/napi.json) confronta sei configurazioni in 30 contesti. Il riferimento usa i budget 64/64/64 e 250 µs in RX. Dimezzando il budget TX o RX si ottengono per ciascuno 28 parità e due peggioramenti. RX 48 pareggia sempre. Con 125 µs quattro casi migliorano e sette peggiorano, con 500 µs quattordici migliorano e due peggiorano. Negli altri casi almeno una metrica migliora mentre un'altra peggiora.

Il controllo storico su F1 è più accurato in RX. L'errore assoluto medio del modello è 85,00 IRQ/MiB sul doppio e 87,48 sul singolo. Il migliore controllo che esclude a turno il blocco da predire ottiene 1,28 e 3,70. Conservare il riferimento semplice per questa stima. [Gli intervalli di CPU](evidence/eth06/f6-86-v1/audit.json) ricostruiti a 100 Hz per i quattro confronti a memoria uguale del turno 85 includono tutti lo zero. La perturbazione rimane indeterminata. Nessun aggiornamento dei coefficienti dalla validazione.

Il [modello ACK e coda](evidence/eth06/f6-86-v1/ack.json) considera anche la possibilità che il duplicato anticipi l'ACK osservato. Togliendo idealmente il solo rinvio dell'ACK spariscono 54 delle 162 repliche simulate nella griglia di 864 casi. Il conteggio dipende dalla griglia e non stima una probabilità. Allargare la coda può nascondere il ritardo al produttore mentre la consegna resta ferma. Manca l'attribuzione temporale tra ingresso in send, coda, disponibilità del thread, risveglio e ACK al peer.

## Quali servizi evitano il passaggio del file in spazio utente?

**HTTP statico e ReadyMedia hanno prove dirette di sendfile. NFSv3 è il controllo più interessante per lo splice interno al kernel.** La via di Samba dipende dalla protezione del messaggio. HTTPS, SFTP e le applicazioni peer richiedono lavoro sui dati nel processo. Per attribuire un beneficio comune al driver, confrontare anche un percorso da file che già evita la copia applicativa.

La revisione incrocia [server e percorsi Linux](https://github.com/LoreXaI/Revival-OS/blob/2cefd307e4a21e95c5485bb68eda9430a727d519/tools/kirkwood-sim/qk01/eth06/F6-PERCORSI.md), [streaming e peer](https://github.com/LoreXaI/Revival-OS/blob/2cefd307e4a21e95c5485bb68eda9430a727d519/tools/kirkwood-sim/qk01/eth06/F6-CONVIVENZA.md) e [lotti SMB/CESA](#quale-lotto-interno-conviene-a-s1-direct). TX e RX sono visti dal NAS. La colonna prova indica il livello massimo di attribuzione per la chiamata descritta. Un ELF che importa un simbolo indica disponibilità. Un ritorno positivo legato ai descrittori e alla quantità trasferita ne attesta l'uso in quella prova. Rimangono intestazioni, controllo del protocollo, gestione delle pagine, eventuali copie interne, checksum e DMA.

| ID e servizio | Payload e primitive | Prova, limite e confronto utile |
|---|---|---|
| F3.2a HTTP | TX statico con writev per intestazioni e sendfile64 per file. Ripiego a buffer possibile. | [ELF P4 in QEMU user](evidence/eth06/paths-88-v1/paths.json). Controllare backend predefinito e writev sullo stesso oggetto. Nessuna apertura HTTP sulla LAN. |
| F3.2b HTTPS | Lettura a blocchi fino a 16 KiB, SSL_write e socket. KTLS assente in H3. | TLS 1.3 verificato. Confrontare suite a identica autenticazione, separando handshake, dati statici e CGI. PUT statico respinto. |
| F3.3 NFSv3 TCP | TX in nfsd, possibile splice dalla cache delle pagine o lettura iterativa. SunRPC può usare MSG_SPLICE_PAGES in entrambi i casi. RX usa scrittura iterativa. | Entrambi i rami nel modulo H3. La scelta sulla singola READ rimane ignota. Fissare rsize, wsize, profondità e stabilità, misurare COMMIT e drenaggio. |
| F3.4 SMB cifrato | VFS e iovec in spazio utente. S1 interviene sulla READ. Restano copie in AF_ALG. | [Percorso Direct su H3](eth06.md#sei-coppie-stock-e-direct-su-h3). Separare taglia della READ, profondità e lotto. PUT da trattare a parte. |
| F3.5 SMB senza cifratura | La firma obbligatoria esclude sendfile in lettura. In RX verificare l'idoneità di recvfile e del percorso tramite pipe prima di attribuire splice. | [RC25 in guest isolato](https://github.com/LoreXaI/Revival-OS/blob/5a193c8a1ffefe823bb6e562b49ed6c7b6202528/docs/evidence/protocol-efficiency/samba.md#L69) senza firma né cifratura, AIO lettura spento. Tre coppie, 0 contro 128 sendfile riusciti per 8 MiB, CPU 52,50 ms/MiB in entrambi. Firma e cifratura dei singoli PDU del [turno 83](evidence/eth06/turn83-v1/sign.json) non attestate dalla sola negoziazione. |
| F3.6 SFTP | read/write con buffer e posizionamento per richiesta. SSH aggiunge incapsulamento, autenticazione e cifratura. | Sottosistema standalone su pipe verificato nei due sensi. Per le suite usare le [sessioni complete](evidence/eth06/turn83-v1/protocol.json) e distinguere il servizio dati dalla gestione. |
| F3.7 DLNA | Range con sendfile64 e ripiego read/write. Catalogo e scansione separati dal figlio HTTP. | 18 ritorni positivi per 171.619 B cumulativi nella fixture storica. Le [39 richieste per fase col film](evidence/eth06/turn83-v1/decode.json) appartengono a un altro test. |
| F3.8a rTorrent | mmap dei pezzi e socket send/recv. Restano trasferimenti TCP, fault, hash e writeback. | Sorgenti e import ELF, [8 MiB e 256 pezzi nel guest](evidence/eth06/turn83-v1/rtorrent.json). Isolare il recheck senza traffico. Nessuna prova di sendfile o MSG_ZEROCOPY nel trasferimento. |
| F3.8b aMule | Asio, ricezione fino a 256 KiB e copia applicativa. File mappabile. Pubblicazione tramite rename o copia a blocchi di 128 KiB con sincronizzazione fra mount distinti. | Sorgenti e [12 MiB su due guest](evidence/eth06/turn83-v1/amule.json). Separare trasferimento, hash, rename e copia completa. L'uso di mmap non elimina la copia lato socket. |

### Quanto cambia il percorso con lo stesso file?

[Tracce ridotte del lotto 88](evidence/eth06/paths-88-v1/paths.json), 4 MiB sintetici confrontati byte per byte. I binari ARM e le librerie TLS controllati coincidono con la p1 P4. QEMU user in modalità ARM926 usa il kernel del PC. Le tracce riguardano chiamate del programma ARM fra apertura e chiusura del file. I conteggi riportano ritorni positivi. Nessun tempo della prova con tracciamento viene trasferito al Kirkwood.

| Stesso oggetto | Operazioni sul file | Altra attività osservata |
|---|---:|---|
| HTTP predefinito | 17 sendfile64 | Un writev di 253 B per le intestazioni |
| HTTP con backend writev | 257 preadv | Un writev di intestazioni e 257 write per il corpo |
| HTTPS TLS 1.3 | 257 preadv | 258 write sul socket dopo apertura, inclusi dati TLS di controllo |
| SFTP GET e PUT | 128 read e 128 write rispettivamente | Un trasferimento per verso, blocchi 32 KiB, profondità uno, trasporto locale su pipe |

Il controllo HTTP aggiunge **497 operazioni riuscite** sul file e sul socket rispetto al percorso predefinito. A 4 MiB/s, per spiegare un punto percentuale di core con un solo fattore servirebbero circa 20,1 µs per operazione aggiuntiva oppure 2,38 ns per byte. Sono soglie di sensibilità alternative. Il tempo di ciascuna operazione include lavoro diverso. Nelle due varianti con preadv si osservano anche 258 chiamate ARM 392 non implementate dall'emulatore, escluse dal conto. H3 espone preadv2 e Lighttpd può usare RWF_NOWAIT. Usare lo stesso percorso logico del file fra tmpfs ed ext4, perché i prefissi della directory possono cambiare il ramo scelto.

### Dove si contendono il core?

Il [riesame della concorrenza](evidence/eth06/paths-88-v1/study.json) ricostruisce i confronti dai dati originali. Nel [guest RAID1 con due 8139cp](evidence/eth06/turn83-v1/dual.json) a domanda libera NFS impiega il 57–62% in più insieme a SMB. NFS termina prima della consegna del primo MiB SMB. Una durata comune dei processi da sola non dimostra progressione simultanea dei payload. A 125 ms per MiB e per servizio la sovrapposizione minima è 3,302 e 3,504 s. NFS impiega il 5,1–6,3% in più, mentre il segno cambia per SMB scambiando i ruoli. Mancano repliche per attribuire l'effetto alla porta. Sul [Kirkwood con GE0 e GE1](evidence/eth06/mixed84-v1/mixed.json) HTTPS da 4 MiB rientra nell'intervallo SMB da 49 MiB. Mancano singoli equivalenti a quella coppia e ruoli invertiti.

**Rete simulata.** Si riproducono esattamente i 12 controlli H3 del modello [NAPI](evidence/eth06/f6-86-v1/napi.json) e si confrontano altre 24 condizioni con indisponibilità iniziale del core di 250 µs o 1 ms. Stessi 512 KiB, scritture 64 KiB, domanda totale 4 o 64 MiB/s, uno o due flussi sulla stessa porta o due porte. A 64 MiB/s le due porte in RX passano da 88 a 85 poll con attesa iniziale di 1 ms, ma il peggiore p95 fra le porte sale da 0,837 a 1,394 ms. **Meno poll possono accompagnarsi a maggiore latenza.** Il tempo contabile residuo per MiB passa da 10,98 a 9,02 ms. È il periodo nominale meno la CPU simulata incluso il drenaggio, normalizzato per dose. Non equivale a tempo contiguo disponibile per un servizio. Il profilo a 64 MiB/s è imposto e il blocco è sintetico.

**Storage simulato.** Il [confronto appaiato](evidence/eth06/paths-88-v1/storage.json) riusa [QK-01](qk01.md) con 9.317 trame e 3.404 operazioni dei membri RAID1. A emissioni fisse si azzerano solo le richieste ai membri, con tre allineamenti, produttori software o CESA e bus FIFO a 256 MiB/s. Nella variante CESA centrale, aggiungendo lo storage il p95 dell'attesa di un altro task durante i GET passa da 255 a 258 µs. Sui 453 istanti abbinati, 61 peggiorano e 52 migliorano. Lo scarto peggiore è +703 µs. Il controllo senza richieste ai membri non riproduce un filesystem tmpfs. Non c'è retroazione sui tempi di emissione e non si confrontano le percentuali CPU di orizzonti diversi.

### Quali confronti portare al banco?

La [matrice filtrabile](evidence/eth06/paths-88-v1/matrix.csv) comprende 15 percorsi direzionali, due supporti, due porte primarie, due profili e quattro configurazioni. Le 480 righe definiscono condizioni confrontabili entro gli stessi 38 obiettivi. Nessuna riga autorizza un carico. Usare TX e RX dal punto di vista del NAS. Per isolare il trasporto il compagno è un secondo flusso omogeneo nello stesso verso. Poi sostituirlo con il servizio concorrente esplicitando verso, dose e intervallo comune.

1. **A parità di domanda totale**, singolo 32 MiB a 4 MiB/s contro due flussi da 16 MiB a 2 MiB/s ciascuno, sulla stessa porta e poi su porte distinte. **A parità di servizio**, confrontare anche ciascun flusso con il proprio singolo da 16 MiB a 2 MiB/s. Ripetere il disegno a domanda libera separando durata e sovrapposizione. Nessuna attribuzione se cambia anche il client senza controllo incrociato.
2. **A parità di file**, distinguere tmpfs, cache calda e RAID1 con I/O confermato dai membri. Vincolare identità, allocazione, spazio, protezioni, metodi ammessi, digest e rientro. Per le scritture distinguere ultima consegna, sincronizzazione e durata del drenaggio. Non aprire un secondo export NFS, né rendere accessibili servizi privati attraverso GE1. Servizi e livelli di protezione non isolabili restano nel guest.
3. **Per la continuità**, conservare i profili naturali distinti dalla griglia sintetica. Riprendere SMB + NFS cadenzati e SMB + HTTPS a ruoli scambiati. Sul film confrontare sola decodifica, recheck, rename e copia fra mount. Misurare massima pausa, p99, minimi su 1 e 5 s e recupero per entrambi i servizi. Separare le uscite FFmpeg dalla presentazione reale. Confermare il GET lungo da 4.097 MiB solo con SD1 coerente.
4. **Per la scelta F6**, una proposta comune al driver deve conservare integrità e progresso di entrambi i servizi e mostrare beneficio oltre S1. Prima confrontare il riarmo in condizioni MISSED e il refill RX con HTTP o DLNA e NFS, poi con servizio protetto e peer concorrente. Contabilizzare CPU globale e dei processi, IRQ, softirq, perdite, ritrasmissioni e occupazione delle code. Un vantaggio esclusivo del confezionamento S1 resta una scelta SMB.

## Graduatoria per la qualifica

Graduatoria storica di ae9b216. La [selezione 89](#quali-patch-resistono-alla-prova-di-ablazione) restringe le alternative da portare al banco.

La priorità combina beneficio osservabile al client, CPU, latenza, rischi di correttezza, complessità e costo della verifica. Le modifiche al driver sono ipotesi circoscritte da confrontare con H3. L'[analisi di sorgenti, precedenti netdev e alternative Marvell](https://github.com/LoreXaI/Revival-OS/blob/8e920262bdea2741f33c2f7590527715ea192e88/tools/kirkwood-sim/qk01/eth06/F6-LINUX.md) documenta anche le strade già scartate.

| Priorità | Intervento e beneficio | CPU e latenza | Correttezza, complessità e costo di qualifica |
|---|---|---|---|
| 1 | [Limite Samba di 1 MiB](evidence/eth06/turn84-v1/read-1024.patch) per il listener isolato. Migliore continuità predefinita fra i cinque tagli. | Più chiamate e copie di 8 MiB. CPU globale ignota. 2 MiB come alternativa di costo e 960 KiB di latenza a profondità uno. | Delta di configurazione reversibile, costo contenuto. A pari cifratura e digest verificare crediti, code finali, consumo totale, servizio concorrente e ripristino di 8 MiB. |
| 1a | Nel ramo SMB, [iov 120](#quale-lotto-interno-conviene-a-s1-direct) contro Direct 120 alla stessa READ. | Elimina la raccolta. Segno CPU incerto. Nessuna attesa di rete rimossa per costruzione. | Costo medio. Garantire stabilità dei vettori, errori e autenticazione. Ripristinare il modulo di riferimento. |
| 1b | iov 132 contro iov 120. A 8 MiB tenere anche first128 come controllo. | Meno chiamate, più nodi RX possibili. CPU e continuità da verificare insieme. | Qualifica più costosa per pressione sui socket e memoria. first128 aggiunge due prime lunghezze distinte. split144 resta un controllo sulle copie. |
| 2 | Riarmare gli interrupt solo se il completamento NAPI ha successo. Rispettare il contratto di Linux. | [864 confronti](evidence/eth06/f6-86-v1/rearm.json). Con condizione MISSED forzata e senza fault, 108 casi su 144 evitano un IRQ e un poll. Beneficio temporale aperto. | Codice ridotto, qualifica elevata. Verificare IRQ concorrente, memoria esaurita, retry, budget nullo, chiusura, riapertura e assenza di stallo. |
| 3 | R1, usare la cache NAPI per le intestazioni SKB al refill RX. Potenziale comune a più protocolli. | [54 contesti per quattro percorsi](evidence/eth06/f6-86-v1/cache.json). A freddo, 64 turni da 16 possono richiedere 64 chiamate aggregate anziché 1.024 individuali. Lavoro per frame residuo e latenza da misurare. | Complessità media, qualifica elevata. Controllare allineamento, lunghezze, pressione memoria, ripiego, DMA e più porte. |
| 4 | Valutare separatamente il rilascio TX compatibile con la cache NAPI e poi l'interazione con R1. | Possibile riuso sullo stesso core, dipendente da disponibilità e ordine. Nessun guadagno CPU garantito. | Costo medio-alto. Limitare ai completamenti con contesto e budget validi. Conservare rilascio ordinario per arresto, errore e fuori poll. |

**Da accantonare per ora.** 1.920 KiB perde sul costo e sulle pause predefinite rispetto a 2 MiB. 256 KiB rimane un [controllo di granularità](evidence/eth06/turn84-v1/read-256.patch) con 196 READ e 4.704 chiamate. Attendere un costo residuo dimostrato prima di R1B, Page Pool o mapping persistente. Nessuna modifica preventiva a TSO, GRO, ACK, timer, code, priorità o budget. Gli 11 completamenti negati su 13.216 tentativi nel turno 85 documentano la presenza del caso, senza attribuzione a una causa specifica. La priorità del riarmo deriva dal contratto NAPI.

Il criterio per promuovere SMB è un beneficio di continuità ripetibile rispetto a 8 MiB senza degradare integrità, CPU totale, banda sostenuta o convivenza. Una regressione o un confronto inconcludente lascia il riferimento invariato. Il ramo sperimentale contiene il modello e le prove. La decisione di integrazione resta F6.2.

## Quanto costa osservare la cache NAPI?

**Selezionata la variante 91 R4 per un unico turno NOR.** Il [perimetro congelato](evidence/eth06/reduction-92-v1/scope.json) richiede il raccordo e la verifica indipendente di B prima dell’avvio. Il kit 89 originale resta il riferimento e il ripiego prima della NOR. Dopo l’avvio della 91 un guasto della sonda richiede disarmo e rientro verificato. Nessun secondo passaggio diagnostico. La perturbazione fisica è ancora da misurare. Nessuna modifica alla candidata, alle finaliste statiche o ai coefficienti congelati.

### Quanto risolve il timer nativo?

Il [riscontro storico sul TS-419P+](evidence/eth06/cache-91-v1/checks.json) proviene dall'avvio MEM-03 X1D. Mostra Orion attivo, 200 MHz, risoluzione di 5 ns e delay timer registrato. Nella build H3 il Timer 0 a 32 bit è libero, il Timer 1 serve gli eventi. Il registro del Timer 0 scende e il lettore Orion ne inverte i bit. Il giro intero a 200 MHz vale 21,47483648 s. L'intervallo prudenziale di aggiornamento di sched_clock stampato all'avvio è circa metà. La configurazione hardware Kirkwood può selezionare anche 166.666.667 Hz. Sul nuovo avvio ricontrollare sorgente, frequenza riportata dal MAC e quoziente intero tick per jiffy con HZ 100. A 200 MHz sono 2.000.000. Il valore di ripiego del MAC a 133 MHz è motivo per sospendere la conversione.

| Primitiva H3 | Significato e costo osservabile |
|---|---|
| read_current_timer | Restituisce lo stato e un contatore di tick. Il disassemblato H3 mostra la chiamata indiretta al lettore registrato. Sul percorso Orion il lettore fa una lettura MMIO. Costo dal vivo da misurare. |
| get_cycles | Macro ARM sul lettore precedente. Uno zero può anche indicare errore. Preferiamo il controllo esplicito dello stato. |
| sched_clock | Timer Orion con conversione in ns, epoca e controllo della sequenza. Costo dal vivo da misurare. |
| ktime_get_ns | Tempo monotono. Su 139 coppie valide dello stesso esperimento la distanza è sempre 140 ns. |
| jiffies | 10 ms a HZ 100, insufficiente per un lotto di refill. |

[Intervalli e impronte del turno 85](evidence/eth06/cache-91-v1/clocks85.json). Due chiamate adiacenti in t0_finish, dopo il ritorno del corpo del poll. Il decodificatore originale verifica pagina, sequenza e record binari. Passo 97, perdite zero. Nelle finestre 2, 6, 7 e 11 si recuperano 38, 35, 37 e 29 coppie. I 834 timestamp dei sei bordi hanno differenze su una griglia di 5 ns in ciascuna finestra. La 15 rimane esclusa per pacing anche se conserva 32 distanze di 140 ns e due di 145 ns. La distanza osservata di 140 ns corrisponde a 28 tick a 200 MHz. Non stima l'intero costo delle due chiamate, il tempo CPU o la perturbazione sui servizi.

Riscontri su Linux 6.12.119 in [timer-orion.c](https://github.com/gregkh/linux/blob/v6.12.119/drivers/clocksource/timer-orion.c), [delay.c](https://github.com/gregkh/linux/blob/v6.12.119/arch/arm/lib/delay.c), [timex.h](https://github.com/gregkh/linux/blob/v6.12.119/arch/arm/include/asm/timex.h) e [clock Kirkwood](https://github.com/gregkh/linux/blob/v6.12.119/drivers/clk/mvebu/kirkwood.c). Il sorgente, la configurazione e la mappa H3 confermano i lettori. PERF_EVENTS è escluso, sys_perf_event_open risolve sullo stesso indirizzo di sys_ni_syscall. Nei materiali locali non è emerso un contatore di cicli Feroceon 88FR131 documentato e utilizzabile per questa build. Nessuna lettura sperimentale di registri. La disponibilità fisica di altre unità di conteggio resta indeterminata.

### Come separare lavoro e perturbazione?

Il controllo per interfaccia f6_cache91 è indipendente dai selettori NAPI/R1/TX e dalle banche T0 e F2.5. Si avvia a zero. La pagina f6_cache91_stats è leggibile dopo lo stop. Legare la generazione al boot, all'ifindex e al profilo di entrambi i dispositivi. Le sole operazioni strumentate sono i turni di reclaim e refill del poll su H3 UP PREEMPT_NONE. Il contesto deve essere softirq in esecuzione con IRQ abilitate, senza hardirq, NMI o scope annidato. Il conteggio sotto il lock nativo conserva lo stato privato per CPU. Nessun lock trattenuto fra ingresso e uscita, nessuna ulteriore mascheratura IRQ per cronometrare.

- Modo 1 per conteggi diretti di get/put, tentativi e risultati del bulk, scarichi di 32 teste, esclusioni TX per riferimento, fclone e avvelenamento, errori e percorso ordinario. La variazione di profondità da sola resta ambigua.
- Sui due cammini NAPI di page_frag si osservano richieste, fallimenti, cache inizialmente vuota, spazio insufficiente, cambio di pagina, ripiego a 4 KiB e riserva. Un indirizzo uguale dopo esaurimento lascia incerto il riuso. Non si traccia l'ultimo riferimento. Nessun costo attribuito automaticamente a R1.
- Modo 2 per un turno ogni 31, con lavoro effettivo e tempi distinti fra turni ordinari e turni con eventi. Modo 3 per un evento ogni sette, con cronometri distinti di allocazione bulk, free bulk e passaggio di pagina. Nessuna sovrapposizione dei due metodi. Le durate includono eventuali interrupt e lavoro strumentale entro i bordi.
- Modi 4, 5 e 6 per le coppie consecutive del timer nativo, sched_clock e ktime_get_ns, una ogni sette opportunità per direzione. Conservare numero, somma, minimo, massimo, errori e zeri. Il passo fisso può introdurre alias. Mancati campioni, eventi assenti e tempo zero hanno esiti distinti. Nessun p95 ricostruito dalle sole somme.

**Una sola validazione.** La previsione 89 identifica esplicitamente il kernel e6528b85. Il [profilo alternativo 91](evidence/eth06/cache-91-v1/binding.json) associa 5f8fdd38 e note 85c8771a alle stesse previsioni, riferimenti, ordine e sessioni. Prima del via B sceglie una sola immagine. Le due opzioni condividono la madre eth06-t0-89-val e lo storico 17c84dd6. La previsione 89 conserva l'impronta 2a50598e. Per R4 la previsione derivata ha impronta 1074dfb4 e profilo 8bfb0168. Il controllore 89 originale identifica solo 89. Per 91 richiedere su entrambi i dispositivi modo zero e statistiche mai inizializzate (ENODATA) a entrambi i bordi. Un errore di accesso generico non basta. Un aggancio alla nuova immagine va verificato prima del turno. Riprodurre il derivato da QK-01 con `python3 -B -m eth06.f6_profile91`. Il confronto dei valori è consentito dopo la consegna dei grezzi. Nessuna seconda validazione sul medesimo boot.

**Ordine fisico approvato.** Conservare il riferimento H3 esterno. Prima validazione indipendente 89 a selettori 000 e cache spenta, salvo i modi T0 già previsti. Registrare la variante realmente avviata nel manifesto di esecuzione senza riscrivere previsioni, riserve o osservazioni. Se l'identità prescritta è incompatibile, mantenere 89. Chiudere e sigillare prima di usare dati di caratterizzazione. Nel medesimo avvio, usare un lotto separato con T0 e F2.5 spenti, ring caldi, stesse geometrie e pressione. Confrontare OFF → conteggi → OFF nella coppia RX/TX discriminante invertendo le porte se necessario. Confrontare poi conteggi → singolo modo temporale → conteggi. Verificare che gli eventi ricercati si siano realmente verificati. In assenza di scarichi il relativo coefficiente resta mancante.

Confrontare ogni braccio con i due riferimenti, conservando deriva fra bordi, CPU per MiB, IRQ, perdita, ritrasmissioni e pause di consegna. Se la dispersione o il costo della sonda coprono il vantaggio fra finaliste, lasciare il coefficiente irrisolto. La sequenza misura il costo incrementale. Il costo residuo dei rami compilati a sonda spenta resta confuso con le altre differenze di build rispetto a H3. Il confronto binario 89/91 è offline. Per le prestazioni delle finaliste spegnere la diagnostica e ripristinare lo stesso profilo di controllo. Nessun riavvio aggiuntivo per isolare il residuo.

### Come confrontare i costi senza cambiare la sonda?

La [riduzione 92](evidence/eth06/reduction-92-v1/manifest.json) lascia inalterati kernel, sonde, previsioni e dati di validazione. Conservare nel deposito privato di B le pagine sysfs originali con impronta, campi di identità, configurazione delle due porte, carico, clock e stato delle guardie. Applicare il riduttore solo a finestre di caratterizzazione ammesse dopo il sigillo. Le misure di tempo includono eventuali interruzioni.

**Confronto principale.** Nello stesso blocco cambiare un solo bit sulla porta interessata. Confrontare il percorso di riferimento nel kernel diagnostico e la variante a parità di avvio, interfaccia, verso, profilo dell’altra porta, scenario e concorrenza. H3 esterno resta il controllo della build. Nel modo 2 usare i soli turni cronometrati e richiedere uguale numero di turni e uguale lavoro osservato positivo. Per RX contare le richieste di frammento dati e per TX gli SKB trattati. Get e put possono cambiare proprio per effetto della patch. Dividere per essi favorirebbe il percorso che li esercita. Separare i turni ordinari da quelli con eventi e riportare i fallimenti. Un confronto privo di esposizioni uguali rimane mancante.

Il risparmio è la differenza dei tempi totali, riferimento meno variante, divisa per le operazioni comuni. Il simulatore usa il segno opposto. I valori −65 ns RX e −45 ns TX sono ipotesi di scenario. In TX il prezzo del modello si applica al deposito idoneo. Una media per SKB consumato include anche le esclusioni e richiede il controllo dei put effettivi. I dati aggregati consentono di appaiare i blocchi, senza ricostruire la corrispondenza fra singoli poll.

| Domanda | Riduzione e limite |
|---|---|
| Quanto è stabile il riferimento? | Modi 4, 5 e 6 separati. Per lato e configurazione conservare numero, somma, estremi, errori, zeri e differenze fra medie di finestra. Con una sola finestra la deriva resta ignota. |
| Quanto cambia il risultato correggendo il timer? | Per i modi 2 e 3 usare solo il modo 4 dopo verifica di Orion e della frequenza nel boot corrente. Sottrarre una distanza per intervallo cronometrato. Riportare valori originali, stima con la mediana delle medie e intervallo di sensibilità agli estremi delle medie. Conservare anche differenze negative. |
| Si distingue un costo marginale? | Per strato e profilo, su almeno tre finestre distinte con carichi per turno diversi, regredire tempo per turno su operazioni per turno. Ogni finestra pesa una volta. Confrontare intercetta, pendenza, residui e sensibilità all’esclusione di una finestra. Una correzione costante sposta solo l’intercetta. Se ogni blocco ha il proprio riferimento, confrontare anche la pendenza corretta per blocco. |
| È possibile separare refill e flush? | Modo 3 per allocazione bulk, scarico e frontiera di pagina separati. I turni speciali del modo 2 possono combinare gli eventi. Le due serie non sono sincrone. Nessun coefficiente per un evento assente o indistinguibile. |

**Controllo sintetico.** Su 32 operazioni distribuite in due turni, con 140 ns per coppia in entrambi i percorsi si recuperano 65 ns per operazione. Con 300 ns per coppia solo su R1 il divario apparente è 55 ns. Nella [prova con costo correlato al lavoro](evidence/eth06/reduction-92-v1/synthetic.json) la pendenza passa da 310 a 300 ns dopo correzione per blocco, anche con residui nulli prima della correzione. Sul silicio la trasferibilità resta da dimostrare. Se la dispersione, il costo residuo, l’alias del campionamento o la contesa coprono il vantaggio, lasciare il prezzo aperto. La decisione applicativa richiede sonde spente.

**Piano eseguito prima della NOR.** Su H3/P4 il listener D isolato ha confrontato Direct120 a 8, 1, 1 e 8 MiB, una sessione cifrata nuova per ciascun GET RAM da 49 MiB. Cambiano insieme limite server e buffer esplicito del client. Verificati QD1 effettiva, crediti, sequenza, digest, quiete e rientro. Il confronto 1 meno 8 MiB nei due ordini precede la verifica della profondità predefinita. Il [replay degli archivi 81d e 86](evidence/eth06/reduction-92-v1/replay92.json) riproduce 7 e 49 READ. Nel guest 86 il picco col buffer predefinito è 2 e 16, con buffer pari alla READ è 1 in entrambi. Nel lotto fisico 81d il server offriva solo 8 MiB. Questi archivi non misurano il nuovo confronto fisico. A 7 e 49 consegne il p99 al rango superiore coincide col massimo. CPU del processo e CPU globale coprono intervalli diversi.

[Controlli e limiti delle fixture](evidence/eth06/reduction-92-v1/checks.json) · [Impronte del lotto](evidence/eth06/reduction-92-v1/SHA256SUMS.txt). Da QK-01 eseguire `python3 -B -m eth06.test_f6_cost92` per il caso sintetico. Il replay integrale richiede gli archivi privati descritti nel manifesto.

### Ingombro e rientro

[Oggetti ARM](evidence/eth06/cache-91-v1/objects.json) · [Collegamento e ritorno](evidence/eth06/cache-91-v1/link.json) · [Richiesta di memoria](evidence/eth06/cache-91-v1/memory.json) · [Controlli](evidence/eth06/cache-91-v1/checks.json) · [Manifesto](evidence/eth06/cache-91-v1/manifest.json) · [Impronte](evidence/eth06/cache-91-v1/SHA256SUMS.txt).

Il controllo riproduce byte per byte il wrapper 89 e6528b85. R4 5f8fdd38 occupa 1.673.236 B, +2.112 B e 161.772 B liberi su sette settori. Cambiano due membri su 941. Verificati 6.301 export, 1.831 import forti e 49 moduli P4. RootFS1 H3 e p1 P4 invariate. Richiesta di allocazione del netdev per porta da 2.800 a 3.744 B, stessa classe nominale di 4 KiB. I controlli anticipati evitano le chiamate ai cronometri del bulk e dei frammenti a sonda spenta. I frame di get e put tornano da 48/48 B del primo prototipo 91 a 24/32 B come 89, il corpo del poll resta a 112 B. Rimangono carichi, confronti e possibili effetti sulle cache.

Il replay ASan/UBSan e ARM926 in QEMU user usa due allineamenti, otto profili, due stati T0 e sette modi della sonda. Decodificate 384 pagine di statistiche. Esaminati errore timer, giro a zero, perdita di riferimenti, soglie, congelamento e successivo poll a sonda spenta. Lock, clock, rete, pagine e registrazione sysfs sono simulati. Il custode separato supera otto prove BusyBox con mount simulato, compreso EOF dopo errore sulla seconda porta. Prima dell'uso B deve raccordare la nuova identità al controllore e verificare la chiusura del canale con ritorno di entrambe le porte a zero. Il recupero QTS simulato supera sei prove di andata e ritorno. Rifiutati otto wrapper alterati. Il kit 89 è il ripiego prima della scelta. Una volta avviata la variante, il ripiego immediato è disarmare entrambe le sonde. Il rientro programmato resta H3/P4 con la coppia originale d0d61949. Nessuna prova fisica 91 eseguita.

## R1 e riciclo TX richiedono una scelta adattiva?

**Per il turno 89 manteniamo i selettori statici per porta.** Il conteggio delle teste disponibili predice quando occorre rifornire la cache nel modello. Non basta per scegliere il percorso con minore costo. Restano separati la correttezza del riarmo NAPI, il costo delle teste SKB e la disponibilità dei frammenti dati. Questa analisi 90 usa solo il laboratorio offline, conserva i 38 obiettivi e lascia invariati kernel 89, previsioni, campioni riservati e candidata.

### Quanto contano le differenze fra le configurazioni incrociate?

Le cifre indicano riarmo, R1 RX e riciclo TX. GE0 precede GE1. Sono le medesime 364 posizioni simultanee per revisione della [matrice 89](#quali-patch-resistono-alla-prova-di-ablazione). La revisione precedente contiene 336 ingressi distinti. Si confrontano 512 KiB per porta contro `000/000`. Basta una misura peggiore per registrare uno scarto, anche se la CPU migliora.

| Coppia | Prima, meglio / pari / peggio | Dopo, meglio / pari / peggio | Inversioni di giudizio esclusi pareggi |
|---|---:|---:|---:|
| `101/110` | 185 / 56 / 123 | 213 / 56 / 95 | 60 |
| `110/101` | 187 / 56 / 121 | 212 / 56 / 96 | 59 |

Entrambe sono in frontiera 90 volte su 364 dopo la revisione considerando 64 coppie. Rispetto alle stesse assegnazioni senza riarmo migliorano in 28 casi MISSED forzati e pareggiano in 336. Il segnale utile al riarmo è il risultato effettivo del completamento.

**Ampiezza dopo la revisione in µs**, mediana / p95 / massimo delle sole differenze del segno indicato. Il p95 nella riga latenza è già una misura per scenario. Il p95 nella cella descrive la distribuzione degli scarti fra scenari. Il [CSV delle ampiezze](evidence/eth06/adaptive-90-v1/magnitudes.csv) contiene anche numerosità, controlli, massimi e revisione precedente. Le [distribuzioni complete](evidence/eth06/adaptive-90-v1/tails.json) riportano percentuali, soglie e identificativi.

| Metrica | Vantaggio 101/110 | Costo 101/110 | Vantaggio 110/101 | Costo 110/101 |
|---|---:|---:|---:|---:|
| CPU | 4,28 / 18,76 / 38,24 | 2,68 / 14,84 / 22,60 | 4,28 / 18,76 / 38,24 | 2,68 / 14,84 / 22,60 |
| Fine drenaggio | 0,195 / 0,305 / 0,305 | 0,04 / 0,19 / 0,19 | 0,26 / 0,305 / 0,305 | 0,04 / 0,19 / 0,19 |
| Servizio p95 | 0,755 / 2,03 / 2,03 | 0,19 / 1,88 / 1,88 | 0,455 / 2,03 / 2,03 | 0,189 / 1,88 / 1,88 |
| Servizio massimo | 0,435 / 2,03 / 2,03 | 0,19 / 1,88 / 1,88 | 0,43 / 2,03 / 2,03 | 0,19 / 1,88 / 1,88 |
| Latenza p95 GE0 | 0,175 / 2,03 / 2,03 | 0,04 / 1,19 / 1,19 | 0,26 / 2,03 / 2,03 | 0,04 / 0,19 / 0,805 |
| Latenza p95 GE1 | 0,26 / 2,03 / 2,03 | 0,04 / 0,19 / 0,805 | 0,175 / 2,03 / 2,03 | 0,04 / 1,189 / 1,189 |
| Pausa GE0 | 0,22 / 1,066 / 1,52 | 0,175 / 1,19 / 1,19 | 0,465 / 18,335 / 18,335 | 1,13 / 1,15 / 8,47 |
| Pausa GE1 | 0,465 / 18,335 / 18,335 | 1,13 / 1,15 / 1,15 | 0,855 / 1,85 / 1,85 | 0,175 / 1,13 / 1,13 |

Ciascuna coppia peggiora almeno una metrica di servizio in 25 casi di almeno 1 µs, nessuna arriva a 10 µs. Prima della revisione una per coppia superava 10 µs. Il massimo attuale, 8,47 µs sulla pausa GE0 del caso 77, si aggiunge a 1.479,257 µs. In 10 casi per coppia un beneficio supera 10 µs. Sono soglie di lettura, senza valore di SLA. Questi scarti restano piccoli rispetto alle pause applicative nell'ordine dei millisecondi, mentre 1,88 µs merita attenzione su un lavoro sintetico di 25 µs. Restano aperti SMB lungo, concorrenza reale e caso Windows.

### Quanto dipendono i 103 scarti dai costi presunti?

[Profili, confronti appaiati e casi singoli](evidence/eth06/adaptive-90-v1/prices.json). Confronto di `111/111` con `000/000`. Per separare i coefficienti dall'idoneità delle teste TX si usano le stesse 56 geometrie coperte da ciascun profilo. Le altre 84 sensibilità non hanno tutti i controlli.

| Profilo | Scarti precedenti / casi | Scarti attuali / casi | Su 56 comuni, prima → dopo |
|---|---:|---:|---:|
| adverse | 56 / 56 | 56 / 56 | 56 → 56 |
| sparse | 13 / 56 | 15 / 56 | 13 → 15 |
| benefit | 24 / 126 | 19 / 126 | 9 → 4 |
| no_tx | 17 / 56 | 13 / 56 | 17 → 13 |
| neutral | 1 / 70 | 0 / 70 | 0 → 0 |

In 41 geometrie il solo profilo avverso produce lo scarto. Passando da adverse a sparse cambia il costo a parità di una testa idonea ogni quattro. Spariscono 41 scarti e ne restano 15. Da sparse a benefit cambiano solo le teste idonee. Ne spariscono altri 11. Tre geometrie peggiorano con tutti i profili non neutri, sempre rTorrent TX con SFTP RX a 32+32 MiB/s. Nelle 84 sensibilità i 15 scarti aggiuntivi di benefit si distribuiscono fra limite TSO 8 (6), ACK frequenti (5), cache iniziale (2) e blocco iniziale (2).

I 56 casi adverse aumentano il tempo CPU di 16,26 / 29,62 / 29,62 µs per mediana, p95 e massimo. In 24 peggiora un servizio di almeno 1 µs. Nei restanti 47 scarti della matrice la CPU scende e l'aumento massimo sui servizi è 0,9 µs. Le frequenze descrivono la scelta delle condizioni sintetiche.

### Quanta CPU potrebbe risparmiare una scelta perfetta?

[Limiti teorici e tutti i confronti che cambiano solo R1](evidence/eth06/adaptive-90-v1/static.json). Con riarmo attivo fisso si sceglie una delle 16 combinazioni RX/TX per finestra, conoscendo l'esito e a costo decisionale zero. Per ciascun criterio il riferimento è la statica con minore tempo CPU totale ammessa in ogni caso. Il limite vale per la scelta iniziale. Una decisione dentro il poll richiede una verifica propria.

| Obiettivo | Prima | Dopo | Statica di confronto dopo |
|---|---:|---:|---|
| R1 con TX spento | 0,07146% | 0,04281% | 110/110 |
| R1 con TX attivo | 0,06666% | 0,04158% | 111/111 |
| RX e TX congiunti | 0,06975% | 0,04213% | 111/111 |
| Congiunti senza alcun aumento sulle altre sette metriche rispetto a 100/100 | 0,35613% | 0,21618% | 100/100 |

Il limite CPU attuale è 2.260 ns per MiB, mediana 0, p95 16.260 e massimo 29.620 ns. Tutto il margine è concentrato nelle 56 righe adverse. Nascondendo solo il profilo di prezzo e idoneità, anche conoscendo in anticipo gli altri assi, il vantaggio medio della selezione iniziale sulla CPU diventa zero. A profilo fisso la migliore statica eguaglia il minimo per finestra in tutti e cinque i profili. Con vincolo stretto di continuità il margine a profilo nascosto rimane 5.069 ns per MiB. Le 60 righe isolate della revisione attuale danno 0,065% per porta prima di nascondere il profilo, zero dopo.

Sui 23.296 confronti per revisione che cambiano unicamente il bit RX di una porta, compresi i due riarmi asimmetrici, 15.168 migliorano la CPU dopo la revisione e 12.348 la migliorano senza altri peggioramenti. Prima erano 14.224 e 10.792. Il guadagno CPU da solo non seleziona la politica del prodotto.

### Quando serve conoscere la cache delle teste?

Le [sequenze dinamiche](evidence/eth06/adaptive-90-v1/dynamic.json) aggiungono soltanto l'informazione assente dalle celle statiche. Sono 14 coppie orientate di servizi per cinque profili di costo, due revisioni e quattro passi collegati. Prima 2 e poi 32 MiB/s per porta a fase allineata. Poi si scambiano virtualmente le porte, con fase sfalsata a 32 e infine a 2 MiB/s. Si drenano le code fra passi, conservando occupazione, stime e decisioni. Prima del terzo passo si simula l'esaurimento della cache da parte di altri consumatori. Questo caso non esercita un OOM reale. I controlli a cache vuota devono riprodurre le celle 89.

Al refill la domanda è limitata da buchi, credito residuo e 16 descrittori. Prima del reclaim si conosce il limite di 16 descrittori, mentre le teste effettivamente restituite dipendono anche da riferimenti, errori e fclone. Sono esclusi dalle decisioni identità del servizio, prezzi sintetici, attività futura e attributi successivi al rilascio. Il predittore locale aggiorna la stima con i consumi e i prelievi della propria porta. Quello coordinato usa entrambi i flussi in ordine di esecuzione. Entrambi ipotizzano eleggibilità TX completa. Nel modello l'occupazione esatta è disponibile direttamente.

| Previsione di almeno un rifornimento nel giro RX | Veri positivi / 6.044 | Falsi positivi | Richiamo prima → dopo |
|---|---:|---:|---:|
| Cache inizialmente vuota | 930 | 0 | 12,1% → 15,4% |
| Stima locale inferiore alla domanda | 4.178 | 1.422 | 41,3% → 69,1% |
| Stima coordinata inferiore alla domanda | 4.704 | 876 | 59,7% → 77,8% |
| Occupazione esatta inferiore alla domanda | 6.044 | 0 | 100% → 100% |

Il controllo `111/111` dopo la revisione conta 16.245 giri RX e 26.560 TX. Il risultato perfetto è conseguenza della simulazione di lotti riusciti, senza altre operazioni nel giro. Non stima l'accuratezza reale. Nessuno scarico TX in questo controllo, quindi sensibilità TX indeterminata. La fixture di esaurimento e scarico verifica separatamente il percorso.

**Tempo CPU aggiuntivo medio in ns per MiB rispetto a 111/111** dopo la revisione. Il costo decisionale ipotetico si applica al giro interessato. Le prime quattro regole abilitano R1 se il lotto entra nella cache e consentono TX se 16 depositi non raggiungono 64. L'isteresi aggiunge otto teste di margine per l'attivazione. Le ultime due mantengono TX attivo. Cinque richieste compensano 320 ns a 65 ns per utilizzo nel profilo favorevole. La soglia resta uguale anche nei profili sfavorevoli.

| Regola | 0 ns | 10 ns | 40 ns |
|---|---:|---:|---:|
| Stima locale | +6.040 | +7.569 | +12.155 |
| Stima coordinata | +6.027 | +7.555 | +12.142 |
| Occupazione esatta | +6.480 | +8.009 | +12.595 |
| Occupazione con isteresi | +6.551 | +8.079 | +12.666 |
| Solo domanda RX almeno cinque | +1.622 | +2.202 | +3.943 |
| Domanda RX almeno cinque oppure teste sufficienti | +554 | +1.134 | +2.875 |

L'isteresi riduce i cambi da 4.078 a 816, incluse le prime attivazioni. La regola migliore a costo zero risparmia CPU in 56 passi su 280, in 34 senza peggiorare i servizi. Anche in quel confronto il costo medio aumenta in ciascuna delle sei famiglie di protocolli escluse a turno dalla selezione offline della regola. Gli abbinamenti inversi rimangono nello stesso gruppo. Togliendo a turno un profilo di prezzo, solo sul caso avverso escluso la regola ottiene un risparmio medio a costo zero. È una prova di sensibilità interna. Le politiche sono sei regole piccole e sei controlli statici sulle sequenze, mentre la scelta per finestra sopra usa tutte le 16 configurazioni.

**Decisione.** Nessuna regola provata giustifica un ramo adattivo permanente. Non avviamo SCHED-01. Il [prototipo cache90-v2](evidence/eth06/adaptive-90-v1/cache.json) resta separato. Legge il conteggio nativo per CPU sotto `local_lock_nested_bh` ai bordi dei giri campionati T0, senza trattenere il lock durante allocazione o rilascio. Misura prelievi, depositi, tentativi e fallimenti di rifornimento, scarichi e scarti nei punti effettivi del core. Il saldo da solo sarebbe ambiguo. Un prelievo da vuoto può lasciare 15 teste, un deposito a 63 può lasciarne 32. Le operazioni annidate nel contesto possono contribuire, senza prova dell'identità di un oggetto passato fra porte.

La fixture controllata produce 19 opportunità R1 su 23 giri, 18 carenze previste e 17 tentativi di rifornimento. Un errore introdotto prima del prelievo produce un falso positivo. Gli oggetti ARM aggiungono complessivamente 2.199 B di codice, 20 B di dati e 800 B di BSS. Il frame del getter passa da 24 a 32 B. Il costo residuo dei rami globali anche a T0 spento rimane ignoto. Compilazione e quattro replay host e ARM926 in QEMU user superati. Nessun collegamento o installazione di questo prototipo.

### I frammenti dati possono cambiare la graduatoria?

**Sì, per alcune posizioni e per i singoli casi.** Nel poll ordinario H3 e R1 usano la stessa `napi_alloc_cache.page` della CPU. Il disassemblato ARM conferma le due chiamate a `__page_frag_alloc_align` con lo stesso oggetto. In hard IRQ o a IRQ disabilitati H3 può usare `netdev_alloc_cache`, fuori dal confronto. Nel driver a MTU 1500 la richiesta H3 è 1.536 + 32 B e quella R1 è 1.534 + 32 + 2 B. Con 256 B finali allineati risultano 1.824 B per frammento, oltre alla struttura SKB separata da 192 B. Mapping DMA invariato a 1.536 B. Si vedano Linux 6.12.119 `net/core/skbuff.c` righe 729–875, `mm/page_alloc.c` righe 4978–5099 e [MEM-01, confronto degli allocatori](https://github.com/LoreXaI/Revival-OS/blob/29214f170259a58575da8ffac3a038b355db3cd1/tools/kirkwood-sim/mem01/R1.md).

Un blocco da 32 KiB contiene 17 frammenti, una pagina di ripiego da 4 KiB ne contiene due. Il riuso diretto richiede l'assenza di riferimenti esterni dopo aver tolto il bias e una pagina idonea. Con due ring FIFO pieni da 128 slot, le pagine appena assegnate restano referenziate. Nessun riuso diretto è stato osservato nel modello. I lotti da 16 teste e i blocchi da 17 frammenti hanno fasi indipendenti. La fine della vita dei dati può precedere o seguire quella di una testa.

La [sensibilità sulle pagine](evidence/eth06/adaptive-90-v1/pages.json) usa le 364 condizioni attuali, tutti i 16 assetti a riarmo attivo e il controllo 000/000. Il calendario comune usa i prezzi ipotetici centrali MEM-01. Si sottraggono al costo distribuito 1.220 ns ogni 17 refill e 90 ns ogni 17 ricezioni. Si riaddebitano 1.220 ns per blocco nuovo di ordine 3 o 555 ns per pagina di ordine 0, e 90 ns all'ultimo rilascio. Il costo del tentativo di ordine 3 fallito rimane ignoto. Le due porte condividono cursore e riferimenti logici. Il modello non riproduce il vero allocatore, i cloni e la pressione del sistema.

| Profilo dei dati | Scarti 111/111 | Rispetto ai 103 originari, nuovi / spariti | Scarti 101/110 e 110/101 | Massimo costo di servizio 111/111 |
|---|---:|---:|---:|---:|
| 89 distribuito | 103 | 0 / 0 | 95 e 96 | 1,780 µs |
| Rilascio nel poll | 105 | 12 / 10 | 104 e 107 | 5,080 µs |
| Dati al consumo, ACK nel poll | 104 | 12 / 11 | 113 e 114 | 3,931 µs |
| Come sopra con fase iniziale spostata di otto frammenti | 99 | 8 / 12 | 100 e 112 | 2,636 µs |
| Ripiego continuo su 4 KiB | 103 | 2 / 2 | 97 e 96 | 5,100 µs |

A parità di scenario e di profilo, il numero di blocchi nuovi e quello degli ultimi rilasci coincidono fra le configurazioni. Cambia quando il core paga il costo. La prima posizione per CPU è sempre 111/111. Il rilascio nel poll inverte il secondo e il terzo posto fra 111/110 e 110/111. Il riarmo da solo conserva 28 miglioramenti e 336 parità. Il massimo margine CPU medio della scelta perfetta per finestra resta fra 0,0416% e 0,0436%. Per il banco manteniamo i due versi incrociati e il controllo contrario rTorrent con SFTP se necessario a decidere. Una sonda sulle pagine sarebbe utile solo se l'attribuzione dell'ordine dei rilasci cambiasse una decisione sulla finalista. Nessun turno NOR aggiuntivo.

### Riproduzione delle riduzioni 90

[Manifesto e ingressi](evidence/eth06/adaptive-90-v1/manifest.json) · [Impronte](evidence/eth06/adaptive-90-v1/SHA256SUMS.txt). Da QK-01, GRID contiene gli originali `cells.json` e `legacy.json` del laboratorio 89. In un clone senza archivio è possibile ricostruirli in una cartella nuova con i due comandi seguenti. Ometterli con gli ingressi già disponibili.

```sh
python3 -B -m eth06.f6_factor "$GRID" 10
python3 -B -c 'from pathlib import Path; import sys; from eth06.f6_ablation import paired,pack; p=Path(sys.argv[1]); (p/"legacy.json").open("xb").write(pack(paired(p,10)[0]))' "$GRID"
```

Per replicare le sole estensioni usare WORK e REPORT nuovi. Con i due JSON di sequenza già conservati bastano le ultime due riduzioni. La compilazione ARM del prototipo richiede gli ingressi e la procedura di `eth06/f6_driver/cache90/README.md`.

```sh
python3 -B -m eth06.f6_dynamic90 "$GRID" "$WORK/decisions.json" 10
python3 -B -m eth06.f6_pages90 "$GRID" "$WORK/pages.json" 10
python3 -B -m eth06.f6_reduce90 "$GRID" "$WORK/decisions.json" "$REPORT"
python3 -B -m eth06.f6_page_rank90 "$GRID" "$WORK/pages.json" "$REPORT"
```

## Quali patch resistono alla prova di ablazione?

**Il riarmo condizionale è la prima verifica sul silicio.** Con la revisione 89 nessuna delle tre configurazioni con il solo riarmo peggiora un indicatore. Nessun intervento è universalmente robusto su entrambe le versioni del modello. Il 111 simultaneo resta un controllo di interazione. Questa selezione precede le misure fisiche del turno 94. I 38 obiettivi restano invariati.

Ogni cifra seleziona nell'ordine riarmo condizionale NAPI, R1 al refill RX e rilascio TX compatibile con la cache NAPI. La barra separa GE0 e GE1. `000/000` è il riferimento interno alla build diagnostica. Il controllo H3 ordinario serve a stimare il costo residuo. Gli [otto modi per porta](evidence/eth06/freeze-89-v1/pareto.json) producono 64 coppie per scenario simultaneo.

| Configurazione | Migliora / pari / peggiora prima | Migliora / pari / peggiora dopo | Frontiera dopo, su 364 |
|---|---:|---:|---:|
| 000/000 | 0 / 364 / 0 | 0 / 364 / 0 | 114 |
| 100/100 | 26 / 336 / 2 | 28 / 336 / 0 | 128 |
| 010/010 | 157 / 70 / 137 | 168 / 70 / 126 | 119 |
| 001/001 | 129 / 126 / 109 | 144 / 126 / 94 | 62 |
| 001/010 | 172 / 70 / 122 | 199 / 70 / 95 | 75 |
| 010/001 | 174 / 70 / 120 | 198 / 70 / 96 | 75 |
| 011/011 | 184 / 70 / 110 | 189 / 70 / 105 | 280 |
| 111/111 | 197 / 56 / 111 | 205 / 56 / 103 | 308 |

[Conteggi delle 64 coppie](evidence/eth06/freeze-89-v1/comparison.json). Si minimizzano CPU occupata, risposta p95 e massima del servizio concorrente, orizzonte con drenaggio, latenza p95 e massima pausa fra consegne simulate di ciascuna porta. Migliorare richiede almeno un vantaggio e nessuna regressione rispetto a 000/000. Basta un aumento su una coordinata per classificare un peggioramento. Sulla frontiera di Pareto nessun'altra coppia è migliore senza peggiorare altrove. Le due definizioni consentono a un compromesso sfavorevole su un asse di rimanere in frontiera. Qui si confrontano valori esatti nel simulatore. Differenze submicrosecondo non sono soglie operative.

**Quali usi sono specializzati?** Nelle 130 condizioni GE0 TX e GE1 RX, il riciclo TX su GE0 con R1 su GE1 (`001/010`) migliora 61 volte, pareggia 25 e peggiora 44. Nelle stesse condizioni l'assegnazione opposta (`010/001`) dà 71, 25 e 34. Anche invertendo i flussi, mettere il riciclo TX sulla porta che invia i dati dà 64, 25 e 41, contro 71, 25 e 34 con l'assegnazione opposta. Entrambe le porte trattano anche il traffico di ritorno. Occorre quindi provare anche il verso che contraddice l'ipotesi di riuso più intuitiva.

Con una testa TX idonea ogni quattro, il riciclo TX da solo su entrambe le porte migliora 52 volte su 56 e peggiora quattro volte. Nello stesso gruppo R1 su entrambe dà 43 miglioramenti e 13 peggioramenti. Il pacchetto completo dà 41 e 15. Il costo simulato favorevole per operazione è −65 ns sul refill RX e −45 ns sul rilascio TX idoneo, con 320 ns per rifornire la cache e 480 ns per svuotarla parzialmente. Lo scenario avverso usa invece +10, +15, 480 e 800 ns. Sono ipotesi di sensibilità. Senza teste idonee, il solo riciclo TX pareggia il riferimento in tutti i 56 casi.

### Dove perde 111/111

Gli [scarti prima](evidence/eth06/freeze-89-v1/before-losses.csv) e i [103 scarti dopo](evidence/eth06/freeze-89-v1/after-losses.csv) hanno lo stesso identificativo per condizioni appaiate. Dei 111 peggioramenti precedenti 84 persistono, 27 scompaiono e 19 si aggiungono. Nei 103 casi attuali la CPU migliora 47 volte. Tutti i 56 casi di costo avverso regrediscono, così come 19 di prezzo favorevole, 15 di riciclo scarso e 13 senza teste TX disponibili. Le frequenze dipendono dalla griglia scelta e non stimano probabilità d'uso.

| Metrica peggiorata | Prima, casi | Dopo, casi | Massimo aumento dopo |
|---|---:|---:|---:|
| CPU nel periodo | 58 | 56 | 29.620 ns |
| Orizzonte con drenaggio | 7 | 15 | 515 ns |
| Servizio p95 / massimo | 14 / 16 | 15 / 24 | 1.225 / 1.225 ns |
| Latenza p95 GE0 / GE1 | 34 / 32 | 42 / 41 | 1.210 / 1.209 ns |
| Pausa GE0 / GE1 | 48 / 54 | 35 / 39 | 1.780 / 1.780 ns |

Le colonne possono sovrapporsi. **Togliere R1 su entrambe le porte migliora almeno una metrica negativa in 101 casi, ma elimina tutte le regressioni rispetto a 000/000 solo in 32.** Togliere il riciclo TX aiuta in 32 e risolve in tre. Per il riarmo entrambi i conteggi sono zero. Togliendo R1 solo su GE0 o GE1 i rispettivi conteggi sono 89/21 e 90/21, togliendo il riciclo TX 30/2 e 32/3. In 62 casi nessuna delle nove rimozioni singole o simmetriche basta. In 68 almeno una metrica peggiorata ha un contributo netto delle interazioni. Una rimozione può ridurre un danno e crearne un altro. Queste attribuzioni valgono nel modello.

### Quanto pesa ogni intervento

[Prima, 2.912 righe](evidence/eth06/freeze-89-v1/before.csv) · [Dopo, 2.912 righe](evidence/eth06/freeze-89-v1/after.csv) · [Effetti marginali e interazioni](evidence/eth06/freeze-89-v1/ablation.json).

Nel CSV N, R e T indicano le tre opzioni, 0 e 1 la porta. T0 in questi nomi significa riciclo TX di GE0. Ogni riga riporta una metrica in ns. `keep` è il valore a piena combinazione meno quello con l'opzione rimossa. Un valore positivo indica un costo del mantenimento. `phi60` diviso 60 ripartisce lo scarto fra i sei fattori secondo Shapley. `pair16` diviso 16 è la differenza di differenze media a parità degli altri quattro bit. L'ordine almeno tre è il residuo dell'espansione ancorata a zero. Non sommare contributi Shapley e interazioni. L'aggregato distingue tutti i casi, gli scarti di ogni versione e lo stesso sottoinsieme dei 103 in entrambe.

| Variazione media di CPU sui 364 casi | Prima | Dopo |
|---|---:|---:|
| 111/111 meno 000/000 | −21.384 ns | −10.679 ns |
| Attivare N su entrambe, altre opzioni bilanciate | −35 ns | −34 ns |
| Attivare R su entrambe | −17.212 ns | −9.326 ns |
| Attivare T su entrambe | −4.575 ns | −1.448 ns |
| Interazione R su GE0 e T su GE1 | −702 ns | −199 ns |
| Interazione T su GE0 e R su GE1 | −684 ns | −205 ns |

Gli effetti medi non si sommano come rimozioni dal vertice. Le due interazioni incrociate dopo la revisione variano da −16.702,5 a +907,5 ns. Nei 260 casi a direzioni opposte il modello trasferisce almeno una testa fra porte in 220 confronti con il solo TX sul mittente NAS e R1 sul ricevente. Il segno dipende dalla sequenza dei poll e dalle teste idonee. I contatori fisici possono attestare le chiamate, senza identificare il riuso dello stesso oggetto.

### Che cosa cambia fra le due riduzioni

Si riutilizzano tutte le 23.776 celle del [modello a due porte](evidence/eth06/freeze-89-v1/pareto.json). Ci sono 364 scenari simultanei per 64 coppie e 60 isolati per otto modi. Il confronto precedente ricostruisce solo i controlli mancanti con il profilo nominale F5, TSO fino a otto segmenti e ACK ogni due. Il controllo e due condizioni di sensibilità coincidono in ciascuna delle 14 coppie di servizi quando si ripristinano i valori storici. Restano 336 ingressi distinti prima e 364 dopo. Si preservano le 364 posizioni per confrontare le stesse domande. I duplicati non sono repliche indipendenti.

La revisione usa come ipotesi di partenza 18 segmenti per SKB e un trigger ACK ogni 11 segmenti in TX o 19 in RX, più la coda di ciascuna emissione. Sono i rapporti arrotondati dei 23.552 segmenti teorici con xmit e descrittori RX della finestra 2 e xmit della 6. I contatori includono controllo. Non sono rapporti ACK osservati. Le sensibilità ripristinano separatamente il limite TSO di otto e ACK ogni due. **Il fattore correttivo sui totali IRQ e poll serve al punteggio esterno.** Non altera la durata di una callback. Le differenze nell'ablazione rispondono alla geometria e alla temporizzazione del traffico, con i costi fisici ancora incerti.

Il simulatore mantiene il calendario SIM-05, il singolo core e il bus DMA condiviso. Ogni porta attiva tratta 512 KiB. I profili sintetici dei nove servizi definiscono dimensione delle emissioni e lavoro applicativo, limitando la raffica a due scritture da 64 KiB. I casi simultanei scambiano i ruoli e usano 2 o 32 MiB/s per porta, fase allineata o sfalsata, cinque ipotesi sul costo e disponibilità del riciclo. Si varia anche l'occupazione iniziale della cache, un rifiuto forzato per porta e un blocco iniziale di 1 ms. Il servizio concorrente è un lavoro sintetico di 25 µs rilasciato 32 volte. Queste finestre brevi discriminano meccanismi. Non riproducono un daemon completo, una copia RAID o il throughput libero. I limiti liberi 84a, i 1.536 B di mapping per frame MEM-02 e il controllo Direct di MEM-03 rimangono riferimenti distinti.

## Come si verifica la nuova previsione

Il [derivato di calibrazione](evidence/eth06/freeze-89-v1/calibration.json) conserva la provenienza delle dieci finestre OFF e delle quattro strumentate. Il [verdetto F5 iniziale](evidence/eth06/t0-85-v1/score.json) e la sua previsione restano immutati. La madre 85 è già consumata. I totali interni sono 13.216 IRQ, 13.293 poll e 11 completamenti negati. Le sole coppie OFF/ON/OFF complete a memoria uguale danno +45,781 e +17,188 ms/MiB di CPU globale rispetto al centro dei due OFF, TX singolo e RX doppio. Includono rumore e attività del controllo.

La [serie ordinata della finestra 7](evidence/eth06/freeze-89-v1/clock.json) ricostruisce 3.376 poll F2.5 su 10,096 s fra i marcatori estremi, inclusi 1.547 con dati del flusso. Il totale degli intervalli marcati è 226,492 ms. Il contatore T0 nella stessa finestra comprende 3.513 poll e ha confini diversi. Sullo stesso asse temporale le [512 attese ACK](evidence/eth06/t0-85-v1/ack.json) hanno mediana 243,14 µs, p99 2.288,395 µs e massimo al blocco 189. Una richiesta ipotetica periodica a 1 ms, bloccata solo fino alla fine del poll corrente, incontra un p99 residuo fra 63,025 e 73,295 µs su quattro fasi. Il tempo marcato comprende sonde e interrupt. Non sommarlo alla CPU.

Si applica al conteggio F5 per geometria il rapporto osservato/modello del singolo flusso nella stessa direzione. Gli ancoraggi sono 2 TX e 6 RX. Sulla 7 l'errore assoluto RX scende da 2.631 a 145 sia per IRQ sia per poll. Sulla 11 scende da 2.872 a 327 a fase allineata e da 3.384 a 608 a fase sfalsata. È una verifica interna. TX doppio resta estrapolato.

**Prima fase fisica futura.** B verifica un nuovo avvio e il registro delle sessioni già utilizzate. Profilo `000/000`, GE0 RAM, GE1 collegata silente, 32 MiB totali a 4 MiB/s, singolo o due flussi, T0 passo 97, F2.5 spenta con 8 MiB allocati. [Previsione congelata](evidence/eth06/freeze-89-v1/forecast.json) per `eth06-t0-89-val` prima di ogni misura. TX singolo, RX singolo, RX doppio, TX doppio. Confrontare errori assoluti e firmati con F5 allineato, dichiarare esclusioni e valori mancanti. Nessuna scelta di fase a posteriori. Le altre madri rimangono pendenti. Ulteriore calibrazione soltanto per una lacuna documentata e con dati separati.

## Quali prove possono cambiare la decisione

B ha verificato il piano in sette prove offline, compresi sequenza dei due estremi su pipe, scadenze simulate e rifiuto di un campione finale mancante. Il turno 94 ha poi verificato il collegamento al controllo di avvio. La presenza di traffico su GE1 esclude la finestra dalla validazione GE0 isolata. Errori o scarti interrompono la prova.

**Seconda fase sullo stesso avvio**, dopo chiusura e sigillo della validazione. Non riutilizzare i campioni della prima fase. Le due fasi condividono il boot, il nuovo turno è distinto da 85. B mantiene l'esclusiva. Identici cablaggio, client, porte, RAM e protezioni. Ogni porta ha un proprio riferimento isolato nello stesso verso. A parità di domanda totale confrontare il singolo da 32 MiB a 4 MiB/s con due flussi da 16 MiB a 2 MiB/s e con i rispettivi singoli da 16 MiB a 2 MiB/s a parità di servizio. Scambiare la politica fra porte, senza attribuire al driver le differenze dei client.

1. **Riarmo.** Confrontare 000/000, 100/000 e 000/100, poi 100/100 solo se il contrasto simultaneo resta aperto. Attestare completamenti negati, scritture omesse e progresso. Le sole 28 condizioni discriminanti dopo la revisione forzano MISSED. In precedenza i casi 74 e 78, doppio RX allineato con ACK frequenti, risparmiavano 440 ns di CPU e aggiungevano 440 ns alla pausa su GE0. È il controllo contrario. Nessun rifiuto naturale lascia il beneficio non determinato.
2. **Riciclo.** A verso GE0 TX e GE1 RX confrontare 000/000, 001/000, 000/010 e 001/010. Invertire i ruoli con 010/000, 000/001 e 010/001 e il relativo riferimento. Separare le porte isolate dalla simultaneità. Riportare la differenza di differenze per CPU e latenza di entrambi i servizi. Confrontare 111/000 e 000/111 solo se emerge un vantaggio di combinazione. Il confronto 111/111 contro 101/101 e 110/110 serve solo se la decisione sul pacchetto completo resta aperta.
3. **Applicazioni.** Usare HTTP statico e NFS su fixture ammesse come controlli del trasporto. Separare i carichi non isolabili lasciandoli nel guest. Riprendere SMB cifrato con HTTPS concorrente, ruoli scambiati. Preservare DLNA con completamento aMule e gli altri percorsi nella [matrice](evidence/eth06/paths-88-v1/matrix.csv). Registrare massima pausa, p99, minimi su 1 e 5 s quando osservabili, recupero, CPU, throughput, perdite, ACK e integrità per servizio.
4. **SMB.** Su D confrontare Direct120 8 e 1 MiB, ordine invertito, QD1 reale e digest di 49 MiB. Alla stessa READ confrontare iov120, poi iov132. first128 è il controllo a 8 MiB. Verificare anche la profondità predefinita prima di concludere. Le [144 simulazioni](evidence/eth06/freeze-89-v1/smb.json) coprono 49 e 4.097 MiB a QD1. Il caso Windows di arresto a metà rimane aperto, distinto dai veti SD1 e dalle pause fra READ. Copia lunga Linux solo con SD1 coerente lungo tutta la prova, spazio, isolamento, digest finale e rientro.

### Build diagnostica e rientro

I [controlli offline](evidence/eth06/freeze-89-v1/fixtures.json) comprendono il driver, i moduli S1, l'ABI, le prove di errore e il replay del ritorno. Il wrapper occupa 1.671.124 B, margine 163.884 B. Restano RootFS1 H3 e la p1 P4 invariata con i suoi 49 moduli. Questa coppia esclude i moduli EDMA e forced_shutdown diagnostici di 85. Il backup USB precedente è di soccorso. Non è prevista riscrittura di p1, p2 o GPT, trasferimento USB al PC né avvio intermedio con sola USB. Restano isolamento dei supporti durante QTS, verifica del soccorso, doppie letture e ritorno H3/P4 attestato. Nessun accesso fisico in questa revisione.

A traffico fermo verificare ifindex e modi sui due dispositivi, drenare, congelare, leggere i contatori e rilasciare la generazione. Cambiare solo i valori diversi e rileggere entrambi. Nel caso di modifica parziale tornare ai valori precedenti prima di qualsiasi carico. Scaldare almeno due rotazioni per ring e porta, con avanzamento verificato su ciascuna coda attiva. Separare riscontro del percorso a sonde accese e tempi a sonde spente. Misurare OFF/ON/OFF a memoria costante e OFF rilasciato, con H3 esterno per il costo residuo. Al ritorno confermare 000/000, guardie, servizi, RAID e assenza di residui.

La fixture ARM926 ha verificato 2.048 transizioni o conferme, 128 rientri dopo il secondo cambio rifiutato, 14 alterazioni del decoder e 64 casi del percorso dati fra host e ARM. Su Samba 4.22.11 a 1 MiB iov120 evita 122.816 B di raccolta applicativa, iov132 e first128 passano da 18 a 16 operazioni CBC + ECB. Il test accelerato usa AES-NI dell'host. Prestazioni CESA, riuso effettivo delle teste, costo residuo, avvio e ripristino reali restano da qualificare.

### Alternative archiviate e riproduzione

- READ 960 KiB e 2 MiB restano alternative se il client reale cambia profondità o il costo di 1 MiB è eccessivo. 1.920 KiB perde nel confronto predefinito. 256 KiB aumenta le operazioni. Riaprire questi ultimi solo con una diversa geometria giustificata.
- split144 e altre larghezze interne rimangono controlli su copie, memoria e quota socket. Riaprire se i profili vettoriali falliscono una condizione concreta. Nessun ripristino dello splice AF_ALG storico senza una prova di proprietà e stabilità delle pagine.
- R1B, Page Pool e mapping persistenti richiedono costo residuo dimostrato. TSO, GRO, ACK, timer, code, priorità e budget restano invariati finché manca una causa attribuita. Nessuna promozione da questo confronto. Una futura build candidata rimuoverà selettori e sonde e dovrà superare le regressioni.

[Manifesto](evidence/eth06/freeze-89-v1/manifest.json) · [Impronte](evidence/eth06/freeze-89-v1/SHA256SUMS.txt) · [Codice e fixture](https://github.com/LoreXaI/Revival-OS/tree/0ee1e4f9d3ad1027d53c7679d4c3890d56c18340/tools/kirkwood-sim/qk01/eth06).

Da QK-01, con una directory nuova. I grezzi privati servono a ripetere l'estrazione degli intervalli e la build ARM. Il replay numerico usa i dati pubblici.

```sh
python3 -B -m eth06.f6_factor "$OUT" 10
python3 -B -m eth06.f6_ablation "$OUT" 10
python3 -B -m unittest eth06.test_f6_89 eth06.f6_driver.test_decode eth06.f6_smb.test_limit
```

## Riproduzione

Per il lotto 88 usare il codice `2cefd30` con i [sei allegati](eth06.md#quali-patch-meritano-la-qualifica-f6) depositati successivamente. Da `tools/kirkwood-sim/qk01` i replay verificano anche le impronte delle serie storiche.

```sh
V=../../../wiki/docs/testing/evidence/eth06/paths-88-v1
(cd "$V" && sha256sum -c SHA256SUMS.txt)
python3 -B -m eth06.f6_protocols
python3 -B -m eth06.f6_io
python3 -B -m unittest eth06.test_f6_protocols
```

Per una nuova osservazione su PC servono QEMU user ARM926 nella variabile QEMU, root ARM, immagine P4 verificata, OpenSSL, sftp e debugfs. Usare `python3 -B -m eth06.f6_paths "$ROOT" "$IMAGE" "$NEW"` con directory nuova privata. Il riduttore `python3 -B -m eth06.f6_paths reduce "$NEW" "$MEDIA_TRACE"` richiede anche il log storico privato di ReadyMedia. Conservare solo localmente i log originali. Nel deposito sono conservati lunghezze e risultati delle chiamate pertinenti, senza PID, percorsi o certificati. Le impronte dei grezzi dipendono dall'esecuzione.

### Controlli del lotto 87

Per il lotto 87 usare il codice `d50332f` e gli [allegati S1](eth06.md#quali-patch-meritano-la-qualifica-f6) depositati successivamente. Da `tools/kirkwood-sim/qk01` il replay rigenera in memoria le tabelle e le confronta byte per byte. L'inventario statico di H3 richiede gli ELF e i moduli dell'archivio privato per ripetere l'estrazione.

```sh
V=../../../wiki/docs/testing/evidence/eth06/s1-87-v1
(cd "$V" && sha256sum -c SHA256SUMS.txt)
python3 -B -m eth06.f6_layout
python3 -B -m unittest eth06.test_f6_layout
```

Per eseguire di nuovo le fixture con gli ingressi del laboratorio SMB e due directory nuove, usare `bash eth06/s1lab/run.sh "$OUT"` e `F6_CPU="$CORE" bash eth06/f6_cost.sh "$OUT" "$CLOCK"`. I tempi sono osservazioni. I pin del replay identificano il lotto originale. Per tornare al riferimento escludere la patch della fixture e usare la ricetta F6 del lotto 86. Nessun aggiornamento installato.

### Controlli del lotto 86

[Manifesto](evidence/eth06/f6-86-v1/manifest.json) · [Impronte](evidence/eth06/f6-86-v1/SHA256SUMS.txt) · [Inventario completo](eth06.md#quali-patch-meritano-la-qualifica-f6)

Dal percorso `tools/kirkwood-sim/qk01` della revisione `8e92026` con gli allegati della wiki del ramo sperimentale, eseguire i controlli seguenti. La revisione del codice precede il deposito dei dati.

```sh
V=../../../wiki/docs/testing/evidence/eth06/f6-86-v1
(cd "$V" && sha256sum -c SHA256SUMS.txt)
python3 -B -m eth06.f6
python3 -B -m eth06.f6_verify
python3 -B -m eth06.f6_native_check "$V/native.json"
python3 -B -m eth06.f6_smb_guest "$V/smb.json" | cmp - "$V/smb-report.json"
python3 -B -m eth06.f6_batches "$V" | cmp - "$V/batches.json"
python3 -B -m unittest eth06.test_f6 eth06.test_f6_ack eth06.test_f6_cross eth06.test_f6_napi
python3 -B -m eth06.f5_84 replay
```

Il replay verifica gli estratti deterministici. Per rigenerare il banco S1 usare `bash eth06/f6_s1.sh NUOVA_DIRECTORY` con toolchain ARM, HEADERS, CC, QEMU e ROOTFS del laboratorio SMB. Confrontare `arm.csv` e `ops.csv` con gli allegati. Per riprodurre le due macchine TCP usare il Python QK-01 e `-m eth06.f6_native "$LAB"` con gli ingressi verificati del laboratorio. I tempi possono variare. Per le riduzioni dei grezzi privati usare `eth06.f6_raw85`, `eth06.f6_block` ed `eth06.f6_envelope` passando la radice vendor85 come unico argomento da QK-01. Le opzioni TCP originali mancanti restano irrecuperabili dai soli contatori. Log del journal, CSV integrali, immagini, identità, credenziali e acquisizioni private restano fuori dalla wiki.
