# ETH-06 · Quanto costa trasmettere sulla Gigabit?

**Il confronto è aperto.** Il controllo Samba resta variabile anche senza ritrasmissioni. La configurazione di servizio rimane H3 con S1 sulla [candidata 1.91](https://github.com/LoreXaI/Revival-OS/commit/8caabe228351774008f58f93c66f67821f08e9f4). Per decidere su direct e socket serve un riferimento ripetibile. La sonda di laboratorio ETH-T0 resta separata.

[Collaudi](index.md) · [Decisioni MEM-03](mem03-close.md) · [Simulazione QK-01](qk01.md) · [Sorgenti e test](https://github.com/LoreXaI/Revival-OS/tree/cb7e6f4eb6dbe230af7bce26651d4a4d72a6c8a2/tools/kirkwood-sim/qk01/eth06)

## La dashboard spiega la pausa fra quarta e quinta consegna?

Otto GET Samba isolati hanno trasferito ciascuno 49 MiB verificati da RAM, con sei READ da 8 MiB e una da 1 MiB. Il guardiano è rimasto sempre attivo. Solo le richieste periodiche della dashboard di benchmark cambiano fra OFF e ON. Tutte le finestre hanno zero ritrasmissioni. Con le sonde disattivate il provider di ciascuna risposta rimane ignoto.

| Coppia | Ordine | CPU occupata NAS | CPU worker | Durata GET | Pausa 4→5 |
|---|---|---:|---:|---:|---:|
| 1 | OFF, ON | +3,29 s | +20 ms | +3,030 s | +1,352 s |
| 2 | ON, OFF | −1,48 s | −50 ms | −1,497 s | +0,478 s |
| 3 | ON, OFF | +1,49 s | +30 ms | +1,057 s | +0,388 s |
| 4 | OFF, ON | +2,50 s | −40 ms | +2,062 s | +1,555 s |

Ogni differenza è ON meno OFF. La CPU occupata, metrica primaria, cambia segno e le mediane per ordine sono +2,895 e +0,005 s contro una soglia di 0,5485 s. Anche in OFF varia da 4,55 a 7,28 s. La pausa cresce nelle quattro coppie, un indizio secondario da verificare. I 20 tempi delle risposte dashboard sono disponibili [per singolo GET](evidence/eth06/v1/observer.json). Con pochi campioni conta soprattutto il massimo. Il worker è compreso nel totale. La differenza fra i due include lavoro concorrente e incertezza agli estremi.

Nella coppia 05 di MEM-03 la richiesta 5 era già pendente alla quarta consegna. La richiesta 6 è stata inviata poco dopo. La [ricostruzione delle sei coppie e dello storico P0](evidence/eth06/v1/history.json) distingue anche le direzioni di deriva opposte. P0 registra 2,89 ritrasmissioni per MiB TCP confermato su SMB e 2,51 su NFS in concorrenza. La perdita effettiva sul filo rimane ignota.

## Riferimento TCP iniziale

Con un flusso IPv4 in RAM, blocchi da 64 KiB e MTU 1500, i [due piloti fra PC](evidence/eth06/v1/pc.json) hanno trasferito 8 MiB per verso. Ryzen verso i3 ha raggiunto 4,0003 MiB/s al ricevitore, il verso opposto 3,9998 MiB/s, circa 33,55 Mbit/s. Zero ritrasmissioni nei due flussi. Serve ancora il confronto a domanda maggiore e libera. Il client Intel usa TSO, GSO e GRO attivi. Sulla RTL8168h con Linux Ubuntu 6.8, SG e TSO sono spenti, GSO è richiesto ma inattivo e GRO è attivo. Le impostazioni rimangono quelle osservate.

Il [primo pilota GE0 interrotto](evidence/eth06/v1/interrupted.json) ha concluso il trasferimento e la pulizia. Manca l'età SMART richiesta dalla guardia. Tre finestre successive non sono partite. Il record resta escluso dalla qualifica e dalla calibrazione. La protezione r5 può omettere il campione corrente con dischi in standby. Il tempo di pubblicazione dello stato e l'età della lettura diagnostica sono grandezze diverse.

### Quattro piloti GE0 con dischi in standby

La [nuova serie in RAM](evidence/eth06/v1/ge0.json) distingue la diagnosi in memoria, completa e risalente a oltre 30 minuti prima, dal campione corrente assente. Le verifiche di salute, integrità e pulizia dei quattro trasferimenti sono passate. Ogni direzione ha una sola osservazione da 8 MiB a domanda di 4 MiB/s. Le misure CPU includono gli altri servizi del NAS e il guardiano.

| Verso | Ricezione MiB/s | CPU NAS ms/MiB | Ritrasmissioni | Byte ritrasmessi | Duplicati DSACK |
|---|---:|---:|---:|---:|---:|
| GE0 → Ryzen | 3,981 | 83,75 | 0 | 0 | 0 |
| Ryzen → GE0 | 3,996 | 250,00 | 9 | 3.384 | 9 |
| GE0 → i3 | 3,982 | 81,25 | 0 | 0 | 0 |
| i3 → GE0 | 4,001 | 92,50 | 1 | 376 | 1 |

Il mittente mostra MSS 1.448 byte agli estremi. La media di 376 byte ritrasmessi coincide con il resto di un blocco da 65.536 byte dopo 45 segmenti pieni. I contatori globali delle sonde TCP di recupero aumentano di 9 e 1 sui rispettivi mittenti, senza timeout sul socket. È compatibile con ritrasmissioni di fine raffica. I totali non identificano i segmenti individuali. Va verificata la ripetibilità a pari ritmo e a domanda libera. Nella prova da Ryzen il NAS ha zero tick idle e il processo ricevente consuma 12,77 ms/MiB. Il residuo rimane da attribuire.

Nelle due prove in uscita le trame MAC superano gli SKB accettati di 5.631 in entrambi i casi. Con le ipotesi sotto riportate il residuo in byte è 0 verso Ryzen e 18 verso i3. Il calcolo usa lo stesso intervallo del dispositivo per tutte e quattro le grandezze.

## Come distinguere i due percorsi software

Il driver [implementa TSO in software](https://github.com/torvalds/linux/commit/3ae8f4e0b98). Quando il driver riceve uno SKB aggregato può costruire le testate con `txq_submit_tso()`. In alternativa lo stack può segmentare prima della consegna. [Linux 6.12.119](https://github.com/gregkh/linux/blob/v6.12.119/net/core/sock.c#L2553-L2585) può mantenere GSO sul socket TCP anche con GSO spento sulla porta.

Dopo il riferimento nativo, il piano confronta A (TSO e GSO attivi), B (solo TSO disattivato) e C (entrambi disattivati). Nuove connessioni, domanda pareggiata e libera separate, ritorno ad A verificato fra trattamenti. B e C possono coincidere. Si verifica lo stato effettivo delle funzionalità, mantenendo identici client, SG, GRO, checksum e coalescenza. Qualunque deriva o mancato ripristino sospende il confronto.

H3 conta uno SKB accettato in `tx_packets`. Il MAC conta trame in `good_frames_sent`. Un controllo indipendente confronta i byte aggiuntivi con le testate ripetute e la sequenza finale di controllo della trama (FCS). Nel tentativo escluso si osservano 5.995 trame e 364 SKB sulla porta. Sottraendo 4 byte per trama e 66 per ciascuna delle 5.631 trame aggiuntive, la differenza fra byte MAC e byte del driver lascia 18 byte. È un controllo esplorativo. Letture non atomiche, gestione, traffico estraneo e padding limitano l'attribuzione al singolo socket.

Misuriamo separatamente CPU occupata per MiB utile, avanzamento al ricevitore, ritrasmissioni per MiB confermato, per segmento dati e byte ritrasmessi su inviati. Conserviamo intervalli monotoni locali e drenaggio. I contatori TCP globali includono altri flussi.

### Dalle operazioni ai costi

| Geometria ipotetica per segmento | Descrittori | Nuovi mapping |
|---|---:|---:|
| Testata TSO preallocata e dati contigui | 2 | 1 |
| SKB lineare preparato dallo stack | 1 | 1 |
| Testata ordinaria e un frammento in pagina | 2 | 2 |

Con ETH-T0 si potranno contare mapping, rilasci, copie di frammenti piccoli, linearizzazioni e occupazione del ring agli eventi di invio e recupero. Il ring può avere lavoro pendente ai bordi e le distribuzioni per evento non stimano la permanenza temporale. Se mappature e rilasci crescono insieme, il costo delle due fasi non è separabile dal solo totale. Servono campioni temporali distinti e controlli di risoluzione e perturbazione. Il costo della segmentazione generica richiede osservazione anche a monte del driver.

## Previsioni congelate

Il [modello a due porte](evidence/eth06/v1/ports.json) esplora 78 scenari sintetici. Il [confronto di segmentazione](evidence/eth06/v1/segmentation.json) usa scritture da 64 KiB a 4 e 8 MiB/s. Simula gruppi fino a 8 o 32 segmenti e uno scenario lineare nello stack. Le scritture applicative non delimitano gli SKB reali. Con un MSS ipotetico di 1.448 byte, 64 KiB generano 46 segmenti. La sensibilità ai costi aggiuntivi è calcolata dopo il drenaggio, senza retroazione TCP.

Le stime sintetiche non includono il prezzo reale di mapping, rilascio o segmentazione. Il modulo `txcost` conserva separatamente i costi incrementali e lascia ignoto il totale se manca un costo necessario. I [controlli storici](evidence/eth06/v1/archive.json) già aperti sono esclusi dalla riserva. Per la verifica prospettica si riserva una sessione indipendente prima di leggerla. Se manca GE1 la verifica riguarda solo GE0.

[Manifesto e riproduzione](evidence/eth06/v1/manifest.json) · [Impronte SHA-256](evidence/eth06/v1/SHA256SUMS.txt)
