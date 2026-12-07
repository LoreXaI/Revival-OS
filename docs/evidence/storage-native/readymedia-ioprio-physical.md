# Qualificazione fisica della priorità di scansione ReadyMedia

**Esito.** L'adapter ha isolato correttamente la classe IDLE nel figlio scanner. Il comportamento prestazionale non giustifica di rendere IDLE il default dello scanner ReadyMedia. Conservare la classe ordinaria nella RC25.

Il banco estende la [qualificazione delle priorità I/O](application-ioprio.md) dalla contesa controllata in ARM926 al TS-419P+ in servizio. Il kernel è Linux 6.12.119. Il motore è ReadyMedia 1.3.3 dal pacchetto Media 1.0.2 già archiviato. SHA-256 del binario `3d1399900f254330d67450db770595826e2b999b8f1b3e4d7037bc687df82626`. Un adapter ARMv5 di laboratorio applica `ioprio_set` soltanto al figlio scanner prima dell'apertura di SQLite e ne legge il valore per la verifica. Questo collaudo usa il binario archiviato con l'adapter. Un'eventuale patch del motore richiede una build con la propria review e qualifica.

## Isolamento e dati

- Cartella sintetica temporanea su ext4/RAID1, con circa 1.018 MiB allocati. Il file foreground è un MP4 da 768 MiB con una sezione `free` a contenuto deterministico. La scansione contiene 512 FLAC e 512 MP4 sintetici. Il riferimento del catalogo contiene solo il file foreground.
- Chroot di laboratorio in tmpfs, namespace mount privato, librerie di sistema e media montati in sola lettura, UID/GID del servizio e `PR_SET_NO_NEW_PRIVS`. Database, log e stato sono in RAM. HTTP verificato su loopback. Il client è un programma ARM nativo sul NAS e il suo costo CPU compare nelle misure. La prova riguarda le richieste HTTP Range sul dispositivo e non misura un client LAN.
- Ogni replica ripristina lo stesso catalogo iniziale e applica `POSIX_FADV_DONTNEED` solo ai file sintetici tramite descrittori dedicati. Le cache delle directory e del filesystem possono variare. I settori letti dai membri misurano il traffico effettivo. Scheduler, profondità e politiche di writeback restano quelli in servizio.
- Nelle condizioni con scanner il client si avvia dopo la pubblicazione di `scanning` e la conferma della classe del figlio. I Range richiedono 2 MiB ciascuno, 52 richieste a circa 100 ms di cadenza nominale. Il client controlla risposta 206, `Content-Range` e ogni byte restituito. Misuriamo tempo al primo byte e tempo fino all'ultimo byte. Il runner attiva solo la sua istanza con il normale segnale di scansione. Lo streaming parte dopo l'avvio dello scanner, la stessa sequenza prevista dal confronto quando è in vigore la policy di ammissione. Il tempo dello scanner va dal segnale al primo stato `idle` con catalogo completo, con risoluzione di polling circa 50 ms.

## Matrice A–E da 52 Range per sessione

Venti prove completate, quattro per condizione. Le coppie BE/IDLE con streaming alternano gli ordini B–C, C–B, C–B, B–C. Ogni sessione ha verificato 104 MiB di risposte HTTP. Nelle condizioni B/C tutti i Range iniziano dopo la conferma di avvio e terminano prima della fine dello scanner. Le cifre sono mediane per replica.

| Condizione | p50 / p95 / p99 risposta completa, ms | p95 primo byte, ms | Streaming, MiB/s | Scansione, s | Letture MD, MiB |
| --- | ---: | ---: | ---: | ---: | ---: |
| A · solo streaming | 47,0 / 121,3 / 372,6 | 18,5 | 19,95 | — | 104,71 |
| B · streaming + scanner ordinario | 59,6 / 107,3 / 113,6 | 18,0 | 20,13 | 21,52 | 136,94 |
| C · streaming + scanner IDLE | 56,0 / 99,0 / 135,4 | 18,4 | 20,02 | 26,16 | 137,40 |
| D · solo scanner ordinario | — | — | — | 20,69 | 32,73 |
| E · solo scanner IDLE | — | — | — | 20,30 | 32,59 |

| Coppia | p95 B → C, ms | Durata scanner B → C, s |
| --- | ---: | ---: |
| 1 | 124,0 → 91,6 | 26,05 → 23,37 |
| 2 | 95,8 → 95,6 | 20,94 → 25,96 |
| 3 | 118,8 → 102,4 | 22,10 → 26,66 |
| 4 | 93,0 → 138,8 | 20,71 → 26,35 |

Nel confronto B/C la p95 mediana è scesa del 7,7%, con un'inversione nella quarta coppia. La p99 mediana è aumentata e la durata dello scanner è salita del 21,5%. Il throughput risente della cadenza nominale fissa e risulta simile nelle condizioni con streaming. L'isolato D/E ha avuto volumi di lettura e durate vicini. La p99 di una singola sessione da 52 richieste coincide con il massimo osservato, quindi è particolarmente sensibile agli accessi più lenti.

## Conferma con 150 Range

Cinque prove supplementari con lo stesso ritmo nominale, 300 MiB per sessione e quattro sessioni che si sovrappongono allo scanner. Le due coppie B/C sono B–C e C–B. Tutti i 150 Range di ogni coppia si sono conclusi mentre lo scanner era ancora attivo.

| Condizione e replica | p50 / p95 / p99 risposta completa, ms | Streaming, MiB/s | Scansione, s |
| --- | ---: | ---: | ---: |
| A5 · solo streaming | 45,2 / 85,5 / 107,6 | 20,05 | — |
| B5 · streaming + scanner ordinario | 64,4 / 128,0 / 165,8 | 18,87 | 28,24 |
| C5 · streaming + scanner IDLE | 73,2 / 124,3 / 138,9 | 19,84 | 32,89 |
| C6 · streaming + scanner IDLE | 71,2 / 129,0 / 142,7 | 20,04 | 29,94 |
| B6 · streaming + scanner ordinario | 73,4 / 143,3 / 184,5 | 20,06 | 30,80 |

La p95 è scesa in entrambe le coppie più lunghe. Le mediane sono **135,6 → 126,6 ms** per la p95 e **175,2 → 140,8 ms** per la p99. La p50 mediana è salita da 68,9 a 72,2 ms e lo scanner è passato da 29,52 a 31,41 s. Il risultato nella coda della latenza è favorevole per questa variante, con due repliche per classe. La serie da 52 Range resta il confronto con più repliche e contiene il peggioramento della quarta coppia.

## Contesa, integrità e chiusura

- Sul NAS la CPU attiva di sistema nelle prove B/C è stata fra 91,4% e 94,2%. La profondità media per membro nel tratto di sovrapposizione, calcolata dalla variazione del tempo I/O pesato, ha raggiunto 0,292 nei campioni disponibili. Lo streaming ha letto da entrambi i membri. Il tratto successivo, con il solo scanner, ha concentrato le letture quasi interamente sul primo. I contatori a blocchi confermano I/O fisico e sovrapposizione temporale. L'attribuzione delle singole richieste ai lavori resta indeterminata e la media bassa non esclude picchi brevi. Il banco non riproduce la lunga coda virtuale della prova ARM926. [Perimetro del confronto sintetico](application-ioprio.md#confronto-prestazionale-isolato-sullelevator)
- L'adapter ha verificato la classe grezza ordinaria o IDLE nei **20 scanner**. Tutti i **1.374 Range** hanno restituito il codice 206 e il contenuto atteso, per 2.748 MiB verificati. Di questi, 1.016 Range sono avvenuti interamente durante una scansione. SHA-256 indipendente concorde per un file per formato e controllo SQLite `integrity_check` riuscito sul catalogo finale da 1.025 elementi. I contatori MD e dei membri hanno riportato zero settori scritti nelle 25 finestre misurate.
- La preparazione e la rimozione hanno scritto esclusivamente nella cartella sintetica autorizzata. Dopo il collaudo sono stati rimossi cartella, cataloghi e binari di laboratorio sul NAS. L'array è rimasto con zero membri degradati, sincronizzazione `idle` e contatore errori ext4 a zero.

**Decisione.** Conservare la priorità ordinaria di ReadyMedia. IDLE è funzionalmente confinabile allo scanner, ma il vantaggio dipende dal carico e nelle prove brevi non ripaga il peggioramento osservato in coda e il maggior tempo di scansione. Il confronto non motiva una patch produttiva o un'impostazione aggiuntiva.
