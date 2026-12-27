# ETH-06 F6 · S1 Direct, AF_ALG e trasferimento dei dati

**Su H3 conviene provare il primo lotto CBC con iovec e mantenere il trasporto esistente.** Il ramo skcipher di Linux 6.12.119 copia l’ingresso anche quando arriva da splice. Ripristinare il vecchio percorso comporterebbe il mantenimento di un’interfaccia rimossa a monte per problemi di gestione della memoria. Un cambiamento delle READ di Samba, del confezionamento S1 e del driver nello stesso confronto renderebbe ambigua la causa del miglioramento.

Riesame indipendente, Metodo Revival 1.1. Riferimenti locali main 5a193c8, simulatore c312f81, candidata 1.91 28b861a, Kirkwood H3, P4 derivata. La [scheda F6](https://github.com/LoreXaI/Revival-OS/blob/c312f81/wiki/docs/testing/eth06-f6.md) distingue risultati fisici, ARM926 e simulazioni. Questa nota usa esclusivamente sorgenti, dossier e conteggi derivati. Nessun accesso al banco, modifica di policy o riutilizzo della validazione per la selezione.

## Perché due risposte diverse sullo zero-copy possono sembrare corrette

| Passaggio | Riscontro | Implicazione |
|---|---|---|
| Interfaccia storica | La [documentazione Linux 6.9](https://docs.kernel.org/6.9/crypto/userspace-if.html#zero-copy-interface) descrive vmsplice dal processo alla pipe e splice dalla pipe al socket. | Indica un percorso esistito. Non prova che le stesse operazioni evitino copie in una successiva revisione LTS. |
| Conversione del 2023 | [bf63e250](https://github.com/torvalds/linux/commit/bf63e250c4b1f21696599e0ab7117f4429dcbdc0) abilita MSG_SPLICE_PAGES in AF_ALG. [fb800fa4](https://github.com/torvalds/linux/commit/fb800fa4c1f5aee1238267252e88a7837e645c02) converte il vecchio invio. [dc97391e](https://github.com/torvalds/linux/commit/dc97391e661009eab46783030d2404c9b6e6f2e7) toglie le operazioni sendpage dei socket. | Cambio del collegamento interno per gestire più pagine e folio nella stessa operazione. La sola scomparsa di sendpage non indica una copia. |
| Modifica del 2026 | [ffdd2bc3](https://github.com/torvalds/linux/commit/ffdd2bc378953b525aca61902534e753f1f8e734) di Eric Biggers elimina lo zero-copy all’ingresso di skcipher e aead. Il motivo riguarda stabilità e proprietà della memoria condivisa, modifiche concorrenti e complessità rispetto all’uso effettivo. | Rimangono compatibili splice e sendfile, con copia in memoria del kernel. L’accettazione della chiamata o il digest corretto non provano che una copia sia stata risparmiata. |
| Backport | [6.12.96, ed5905a9](https://cdn.kernel.org/pub/linux/kernel/v6.x/ChangeLog-6.12.96) e [6.18.39, 7465ed15](https://cdn.kernel.org/pub/linux/kernel/v6.x/ChangeLog-6.18.39) registrano lo stesso upstream. | La rimozione è già presente sulla versione 6.12.119 di Revival. Una migrazione successiva a 6.18.y richiede un controllo della versione esatta. |
| Accesso al motore | Il [merge per Linux 7.2](https://lists.openwall.net/linux-kernel/2026/06/15/170) comprende il cambiamento distinto [7524070f](https://github.com/torvalds/linux/commit/7524070f26d8d347c26787dc297fb844baa26abf). Il [bind skcipher 7.2](https://github.com/torvalds/linux/blob/v7.2/crypto/algif_skcipher.c#L293-L301) impone una maschera. In [7.3](https://github.com/torvalds/linux/blob/v7.3/include/crypto/if_alg.h#L253-L255) questa esclude gli algoritmi asincroni, con allocazioni e riservati ai driver. | I tre flag sono presenti nei [driver AES Marvell su H3](https://github.com/gregkh/linux/blob/v6.12.119/drivers/crypto/marvell/cesa/cipher.c#L760-L814). L’eccezione cbc(paes) non riguarda CESA. Un bind generico riuscito potrebbe usare un altro provider. |
| Compatibilità futura | La [documentazione corrente](https://docs.kernel.org/crypto/userspace-if.html) dichiara AF_ALG deprecata e dal 7.3 restringe gli algoritmi predefiniti. | Rileggere la [politica effettiva del ramo](https://github.com/torvalds/linux/blob/v7.3/crypto/algif_skcipher.c#L310-L322). La restrizione dei nomi e la maschera dei provider operano separatamente. Non estendere il supporto introducendo eccezioni locali. |

**Ambito della conclusione.** Il vecchio ramo hash non è il lavoro CCM del progetto. Anche [algif_hash 7.3](https://github.com/torvalds/linux/blob/v7.3/crypto/algif_hash.c#L128) contiene estrazione di pagine. Il testo generale della guida va verificato sul tipo usato. Per S1 il sorgente pertinente è skcipher. L’operazione ricevente del socket AF_ALG è interna al processo che prepara il TX SMB. Non coincide con un RX Ethernet.

## Dove si spende il lavoro su H3

1. Il [launcher](https://github.com/LoreXaI/Revival-OS/blob/4a1a5f817c3cb475c91e356016b69c5ff37f8144/buildroot/full-system/revival-smb-read-only#L228-L298) controlla policy, trasporto del rilascio, manifesti e moduli. La sola configurazione di compilazione non basta perché il trasporto può essere distribuito anche separatamente. La [qualifica storica](https://github.com/LoreXaI/Revival-OS/blob/c312f81/docs/evidence/protocol-efficiency/samba.md) riporta i bind riusciti mv-ecb-aes e mv-cbc-aes sul TS-419P+. La dicitura di idoneità nel launcher non prova l’uso in ogni operazione.
2. La sorgente S1 candidata locale ricostruibile con [run.sh](run.sh) fino al primo controllo SHA ha SHA-256 e86e49428ae46003c5054bfeca146993f108cfdcf442985b7149d443cacc924f, identico al riferimento di f6_s1.sh. Il risparmio di Direct riguarda la raccolta preliminare nel processo. Il primo lotto è adatto a rappresentare prefisso, due intestazioni e payload con quattro vettori quando le lunghezze e l’esclusività lo consentono. Conservare il percorso ordinario per altre geometrie e padding. Il chiamante deve garantire che tutti i vettori restino stabili fino al consumo e che l’uscita sia privata.
3. [vmsplice](https://man7.org/linux/man-pages/man2/vmsplice.2.html) può prestare pagine alla pipe. [splice_to_socket](https://github.com/gregkh/linux/blob/v6.12.119/fs/splice.c#L802-L900) invia con MSG_SPLICE_PAGES. È un [flag interno](https://github.com/gregkh/linux/blob/v6.12.119/include/linux/socket.h#L332-L345) che [il percorso da userspace filtra](https://github.com/gregkh/linux/blob/v6.12.119/net/socket.c#L2611). In [af_alg_sendmsg](https://github.com/gregkh/linux/blob/v6.12.119/crypto/af_alg.c) sia il completamento della pagina parziale sia le nuove pagine usano memcpy_from_msg. Il sorgente H3 consultato ha SHA-256 fd2e8ea29c00070d159a02e16bfc81053c374123b709b8041d0facb2f57032b0. La pipe aggiunge gestione del flusso e degli errori. Nessun risparmio dimostrabile della copia in AF_ALG.
4. [algif_skcipher](https://github.com/gregkh/linux/blob/v6.12.119/crypto/algif_skcipher.c) prepara la richiesta su recv. [af_alg_get_rsgl](https://github.com/gregkh/linux/blob/v6.12.119/crypto/af_alg.c#L1192-L1252) può descrivere direttamente le pagine di uscita. La chiamata sincrona può attendere un provider asincrono. Una RX SGL concatenata non implica automaticamente una seconda richiesta. La preparazione dei contatori, l’operazione in sede per il messaggio intero e la pulizia del workspace restano.
5. Il [percorso Samba 4.22.11](https://github.com/samba-team/samba/blob/samba-4.22.11/source3/smbd/smb2_read.c#L320-L334) esclude il sendfile ordinario per risposte firmate o cifrate. Anche se un percorso di rete può evitare una copia del testo già cifrato, i dati in ingresso al transform non sono già la risposta da trasmettere.

## Vincolo pratico da includere nella graduatoria

Con pagine H3 da 4.096 B le [quote del socket](https://github.com/gregkh/linux/blob/v6.12.119/include/crypto/if_alg.h#L187-L230) sono arrotondate per difetto a pagine. Il figlio operativo è inizializzato da sock_init_data in [af_alg_accept](https://github.com/gregkh/linux/blob/v6.12.119/crypto/af_alg.c#L426-L431), con [default di rete](https://github.com/gregkh/linux/blob/v6.12.119/net/core/sock.c#L3605). Una regolazione sul padre non attesta le quote del figlio. I limiti di invio con socket vuoto sono 122.880 B per un lotto 120 KiB, 131.072 B per 130.560–131.072 B e 135.168 B per 131.168–135.168 B. Occorre verificarli sul figlio, inclusa la disponibilità in ricezione per evitare suddivisioni. L’invio è non bloccante. Se l’operazione è già stata tentata conservare l’abbandono sicuro del messaggio previsto da S1 su errore o risultato corto. Il ripiego sul backend ordinario resta distinto e precedente all’invio.

Il limite di 16 pagine vale per ogni nodo di ricezione. [extract_user_to_sg](https://github.com/gregkh/linux/blob/v6.12.119/lib/scatterlist.c#L1108-L1159) crea le voci per le pagine e il chiamante concatena più nodi. Il workspace osservato ha 32 B prima di blocks. L’allineamento della malloc o dell’ingresso non determina da solo quello del buffer destinazione.

Questa controprova geometrica assume gruppi pieni, dati allineati a blocchi di 16 B e disponibilità completa nei due versi. Per ogni READ di P byte, ripartire separatamente P+144 e P+96 secondo i due lotti. Per first128 assegnare 131.216 e 131.168 al primo lotto delle rispettive fasi, poi 131.072. Sommare per ogni lunghezza L i termini ceil(L/1.920) per i frammenti SRAM teorici e ceil((L + offset)/65.536) per i nodi RX, compreso quello incorporato nella richiesta. Gli offset sono ipotesi relative alla pagina di uscita. Nessun conteggio di chiamate, nodi, frammenti o IRQ sostituisce un tempo CPU.

| Oggetto 49 MiB | Lotti CBC + ECB | Frammenti SRAM ipotetici | Nodi RX offset 0 | Nodi RX offset 64 B |
|---|---:|---:|---:|---:|
| READ 1 MiB, 122.880 | 882 | 53.606 | 1.764 | 1.764 |
| READ 1 MiB, first128 | 784 | 54.096 | 1.666 | 2.352 |
| READ 2 MiB, 130.560 | 834 | 53.558 | 1.618 | 1.618 |
| READ 2 MiB, first128 | 784 | 54.096 | 1.618 | 2.352 |

Per first128 gli invii diminuiscono ma, con destinazione fuori pagina, ogni lotto pieno di 128 KiB occupa tre nodi. Un lotto da 130.560 B resta entro due nodi solo fino all’offset 512 B. Il margine di 120 KiB tollera tutti gli offset. Prima di classificare, confrontare con Direct + riuso a 120 KiB, poi con il solo primo iovec alla stessa dimensione. Verificare anche offset 0, 512, 513 e 4.095 B in un replay dedicato alle geometrie ammesse. Un risultato più favorevole richiede un beneficio aggiuntivo alla migliore singola modifica.

## Confronto con le alternative di rete

- **Continuità al client.** Il [parametro Samba smb2 max read](https://www.samba.org/samba/docs/current/man-html/smb.conf.5.html#SMB2MAXREAD) fissa un massimo negoziato. La richiesta e la profondità dipendono anche dal client. Tenere 8 MiB come controllo, 1 MiB per continuità con client predefinito e 2 MiB per contenere il lavoro. A QD1 il confronto con 960 KiB ha senso solo nello stesso profilo. La prova in ARM926 con un GET per combinazione non identifica il vincitore H3. Verificare prima consegna, pause interne, progressione ordinata, finestra minima a 1 e 5 secondi, CPU totale e integrità del trasferimento. La copia lunga resta esclusa fino al digest completo.
- **Copie di rete.** [MSG_ZEROCOPY](https://docs.kernel.org/networking/msg_zerocopy.html) riguarda altri tipi di socket. Per TCP servono consenso esplicito, conservazione dei buffer fino alla notifica, lettura della coda errori, controllo delle copie differite e memoria immobilizzata. Su 512 MiB la pressione può peggiorare le pause. Una notifica di rilascio non attesta il consumo dell’applicazione remota. L’immagine H3 esaminata ha IO_URING disattivato. Non è giustificato modificare ora il ciclo di vita del buffer cifrato.
- **Riarmo NAPI.** Il [contratto Linux](https://docs.kernel.org/networking/napi.html#datapath-api) supporta il riarmo condizionale solo dopo completamento ammesso, con caso budget zero separato. Mantenere il confronto a budget invariato. Includere completamento negato, arrivo nel frattempo, retry dopo pressione memoria, chiusura e riapertura, assenza di stallo ed equivalenza del servizio. I conteggi MISSED forzati non stimano la frequenza su H3. Il riarmo è una questione di correttezza, non un guadagno percentuale acquisito.
- **RX su un core.** [GRO](https://docs.kernel.org/networking/segmentation-offloads.html#generic-receive-offload) riduce il lavoro a valle. DMA, descrittori e refill precedono l’aggregazione. [RPS e RSS](https://docs.kernel.org/networking/scaling.html) distribuiscono lavoro su più CPU. Sul Kirkwood manca un secondo core. Confrontare R1 con H3 a pari dose e protocollo, contando allocazioni effettive, fallback, CPU globale e p95. Evitare di prezzare le allocazioni con le sole chiamate aggregate.
- **TCP.** [RFC 8985](https://www.rfc-editor.org/rfc/rfc8985.html#section-7) distingue timer di sonda e ritrasmissione ordinaria. I delta del PC e del NAS alla finestra 7, la ripetizione del segmento da 376 B e l’ordine locale sono compatibili con una sonda. Restano ignoti timer al mittente, stato del lettore e opzioni degli ACK. La domanda libera sulle due porte e le ritrasmissioni opposte del NAS hanno firme diverse. Non modificare genericamente il ritmo degli ACK.

## Decisione di revisione

Prima privilegiare il delta iovec a lotto e trasporto invariati per isolare il meccanismo. Conservare i lotti più grandi come ipotesi distinta. Tenere S1 Direct + riuso e il percorso software qualificato come riferimenti, con controllo autonomo di tag, risultato, degrado, consumo di memoria e rientro. Prima di una migrazione kernel verificare disponibilità di entrambi i provider espliciti, servizio utile e prestazioni del ripiego. La dismissione dell’interfaccia generale a monte aumenta il costo di manutenzione futura anche se l’uso circoscritto su H3 ha un precedente favorevole. Una differenza di CPU del worker non vale automaticamente per il NAS.

## Verifica indipendente della graduatoria del lotto 87

Ho verificato con `eth06.f6_layout.model` e `costs` le 76 geometrie per ambiente, i pin e le 912 misure. L’estratto `elapsed.csv` è identico al file misurato, SHA-256 `56fc96ff647d24093ab2b0c748b4680b75653cdb56e11546e27ab34314159a5a`. È un solo lotto. Ho ricalcolato le differenze appaiando ciascun tempo CPU di `tx_read` per round, dimensione della READ e offset di ingresso. Le sei osservazioni per cella coprono tre rotazioni e gli ordini inversi. Il controllo esegue il confronto del risultato dopo l’intervallo cronometrato. Nessun tempo di rete o di CESA è incluso.

| Variante meno riferimento | Meno CPU su PC, 48 coppie | READ 8 MiB, mediana differenze a 0 B | READ 8 MiB, mediana differenze a 56 B |
|---|---:|---:|---:|
| iov 120 KiB − Direct 120 KiB | 24 | +74,3 µs | −54,0 µs |
| iov 132 KiB − Direct 120 KiB | 31 | +184,2 µs | +22,1 µs |
| iov 132 KiB − iov 120 KiB | 27 | +80,2 µs | +31,5 µs |
| first128 − iov fisso a 131.216 B | 35 | −187,3 µs | −85,7 µs |
| first128 − iov 132 KiB | 30 | −109,5 µs | −23,5 µs |
| split144 fisso a 131.216 B − iov 132 KiB | 12 | +53,7 µs | +46,3 µs |

Il conteggio dei segni riassume celle di peso uguale, senza stimare né frequenze operative né significatività. A 1 MiB iov 132 migliora su Direct 120 in 10 coppie su 12. Il vantaggio di first128 su iov 132 interessa 11 coppie su 12 a 8 MiB e soltanto 5 su 12 a 1 MiB. L’ordine è quindi un **ordine di verifica**, con scelte reversibili per geometria.

1. **iov 120 KiB** isola la raccolta saltata a numero di lotti, dimensione del workspace e trasporto invariati. Introduce anche la gestione dei quattro vettori. È il confronto più semplice, con segno incerto sul PC. Su H3 cercherei un risparmio di CPU del servizio mantenendo pause e integrità almeno equivalenti.
2. **iov 132 KiB** è il riferimento a larghezza fissa più interessante per ridurre le richieste a parità di pagine TX cumulative. Su 49 MiB con READ da 8 MiB passa da 846 a 772 richieste e conserva 25.102 pagine TX cumulative. I nodi RX crescono da 1.680 a 2.290, i frammenti SRAM da 53.534 a 53.986. Conta il costo delle 74 richieste evitate rispetto a questi oneri. Il minimo numero di richieste e di pagine TX non minimizza automaticamente i descrittori o la latenza.
3. **first128** merita di restare nel confronto a 8 MiB per il risultato PC e per discriminare la fase di destinazione. Rispetto a 132 KiB occupa 3.952 B in meno di workspace e riduce il picco modellato di memoria utile per il pool. A 49 MiB con READ da 8 MiB richiede 784 lotti e fra 1.582 e 2.352 nodi RX. L’eventuale riduzione della pressione dipende quindi dalla risorsa limitante. L’offset di 56 B nel test è quello del payload di ingresso. Non determina la fase di `w->blocks`.
4. **iov fisso a 131.216 B** separa il cambio di larghezza dopo il primo lotto. A 8 MiB il primo lotto più grande ripetuto fa salire le pagine TX cumulative a 25.834. **split144** separa il costo di un invio aggiuntivo. Entrambi rimangono controlli utili, senza priorità di integrazione.

Una verifica ulteriore delle 4.096 fasi in `readable` conferma il caso limite già previsto nella controverifica privata del kernel. Con quota RX di 32 pagine la richiesta unica non è garantita per 3.583, 4.063 e 4.095 fasi rispettivamente a 130.560, 131.040 e 131.072 B. Con 33 pagine passano tutte le fasi dei lotti da 131.168, 131.216 e 135.168 B. First128 e 132 KiB richiedono quindi la stessa quota prudente. A 120 KiB bastano 30 pagine. Il default statico da 180.224 B copre tutte le geometrie esaminate. Restano da attestare le quote effettive del figlio, il successo delle allocazioni e la geometria del buffer sul target. Le prove col figlio ridotto a 8.192 B in invio verificano lo scarto del risultato parziale. Non misurano il comportamento temporale in pressione RX.

Per rifare i contrasti, dalla directory `tools/kirkwood-sim/qk01` del ramo sperimentale, eseguire il seguente frammento in Python 3 con `-B`.

```python
from statistics import median
from eth06 import f6_layout as f

p = f.FOLDER
model, costs = f.model(p), f.costs(p)
x = {(*key, int(r["offset"]), int(r["round"])): int(r["cpu_ns"])
     for key, r in f.rows(p, "elapsed.csv")}
d, i, b = ("direct", 122880), ("iov", 122880), ("iov", 135168)
h, e, s = ("iov_first128", 131216), ("iov", 131216), ("split144", 131216)
for v, w in [(i,d), (b,d), (b,i), (h,e), (h,b), (s,b)]:
    cells = {(k,a): [x[v+(k,a,r)] - x[w+(k,a,r)] for r in range(6)]
             for k in f.READS for a in (0,56)}
    print(v, w, sum(t < 0 for row in cells.values() for t in row),
          [median(cells[8192,a])/1000 for a in (0,56)])
for n in (*f.BATCHES, 131168):
    print(n, [sum(not f.readable(n,a,q*4096) for a in range(4096))
              for q in (30,32,33,44)])
```
