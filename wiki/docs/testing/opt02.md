# Conviene aumentare il limite NFS o allargare la pipe?

**OPT-02 · laboratorio 1.91 · Linux 6.12.119.** Per il prossimo controllo sul Kirkwood partire da NFSv3 TCP con massimo di 256 KiB e due worker. Conservare la pipe originale e confrontare separatamente il readahead di md0. Il risultato riguarda un guest ARM926 su loopback. La candidata e la stabile non ricevono modifiche. Nessuna scrittura sul NAS o sui registri Marvell.

[Collaudi](index.md) · [Percorsi F6](eth06-f6.md) · [Geometrie storage](mem04c-geometria.md) · [SCHED-00](sched00.md) · [Kit e comandi](https://github.com/LoreXaI/Revival-OS/tree/c2f972f26c78600b68a7329b1bb7303a0728f1bc/tools/kirkwood-sim/opt02)

## Quale lavoro si può evitare con il solo NFSD?

Il massimo automatico dipende dalla memoria gestita esclusa highmem, divisa per 4096 e arrotondata per difetto a potenza di due. Il [codice del server](https://github.com/gregkh/linux/blob/v6.12.119/fs/nfsd/nfssvc.c#L601-L620) spiega i 32 KiB del guest e i 64 KiB storici del NAS. Il secondo valore è il riferimento N64 nel guest. I mount usano la negoziazione ordinaria. Registriamo FSINFO in mountstats, massimo attivo e rsize/wsize del mount. Non abbiamo decodificato la risposta FSINFO sul filo.

Letture sequenziali di 8 MiB con passi applicativi da 1 MiB e pipe originale. Numeri in ordine crescente e decrescente di massimo RPC, senza sonde interne. Il tempo CPU globale comprende entrambi gli endpoint virtuali.

| Massimo | READ | MiB/s a freddo | CPU ms/MiB a freddo | MiB/s a caldo |
|---|---:|---:|---:|---:|
| N64 | 128 | 49,7 / 50,9 | 20 / 18,75 | 59,9 / 60,8 |
| N128 | 64 | 59,8 / 62,0 | 16,25 / 16,25 | 72,9 / 73,1 |
| N256 | 32 | 71,8 / 70,8 | 13,75 / 13,75 | 90,5 / 91,5 |
| N512 | 16 | 83,4 / 84,0 | 12,5 / 12,5 | 103,8 / 104,6 |

Con N256 il tempo trascorso risparmiato rispetto a N64 resta di 5,65 e 5,52 ms/MiB a caldo senza letture MD. Il guadagno non richiede un cambiamento dei dischi. Con passi da 64 KiB, da N128 fino a N1024 le 64 READ per 8 MiB corrispondono a soli 128 KiB **medi**. Sul solo fd client POSIX_FADV_SEQUENTIAL porta N256 da 64 a 33 READ a caldo. Questo controllo separa l'anticipazione lato client da quella del server. La scelta del client conta quanto il massimo annunciato.

N512 merita di restare un controllo. Il vantaggio CPU su N256 nella tabella vale un solo tick da 10 ms per dose. A passi da 1 MiB ci sono otto intervalli, perciò p95 e p99 coincidono col massimo. N256 dispone anche delle controprove concorrenti e di scrittura. Su due worker la dotazione teorica di pagine a rifornimento passa da 152 a 536 KiB per il servizio, oltre alle allocazioni esterne. Verificare la pressione reale.

**NFS-01 per A e B.** Il [delta e la procedura reversibile](https://github.com/LoreXaI/Revival-OS/tree/c2f972f26c78600b68a7329b1bb7303a0728f1bc/tools/kirkwood-sim/opt02/nfs) impostano il massimo prima dei listener. La scrittura a servizio attivo viene respinta nel guest. L'arresto conserva il valore. Ripristinare esplicitamente quello iniziale a servizio fermo e verificarlo al riavvio. Zero scritto vale 1 KiB. Verificati 18 casi di launcher su fixture e la patch inversa. Nel guest due esportazioni successive con protezioni identiche e scritture sincrone da 8 MiB danno 128 e 32 WRITE, un COMMIT per prova, identità anonima e dati riletti integri. Il test di sola lettura include anche il rifiuto della scrittura al mount. Usata la sequenza di comandi su export sintetico, senza installare il launcher modificato nel firmware.

## Il readahead da solo recupera l'aggregazione?

**Sì, nelle prove ARM926 a freddo.** A parità di N256 la variante C cambia unicamente `read_ahead_kb` di md0 da 128 a 256 KiB. Risparmia quasi la metà delle operazioni dei membri senza modificare il kernel. La variante D ne elimina ancora poche e in entrambi gli ordini usa più CPU di C. Il costo di un readahead più ampio interessa tutti i consumatori del volume.

Quattro avvii senza sonde interne, sequenza AC, DB, BD, CA. Pipe e readahead in KiB. Media aritmetica delle due occorrenze per riga. Ogni trasferimento legge 264 MiB su 256 MiB di RAM, con 540.674 settori per MD e altrettanti sommando i due dischi virtuali. Sono inclusi due settori oltre il contenuto. La CPU comprende i due endpoint e il confronto integrale ogni 8 MiB. I dati sono sintetici e uguali nei blocchi ripetuti. Il confronto non distingue uno scambio di blocchi identici.

| Variante | Pipe | Anticipo | Letture MD totali | Letture membri/MiB | IRQ 67/MiB | CPU ms/MiB | MiB/s |
|---|---:|---:|---:|---:|---:|---:|---:|
| A | 64 | 128 | 2.168 | 8,197 | 8,019 | 25,095 | 39,86 |
| B | 256 | 128 | 1.179 | 4,451 | 4,551 | 24,792 | 40,36 |
| C | 64 | 256 | 1.120,5 | 4,229 | 4,299 | 24,394 | 41,01 |
| D | 256 | 256 | 1.091,5 | 4,119 | 4,191 | 24,583 | 40,68 |

A → C nei due ordini riduce la CPU per MiB del 2,71% e 2,88%, aumentando la banda del 2,84% e 2,91%. Le READ NFS restano fra 1.057 e 1.062 nelle quattro dosi A e C. È cambiata la formazione del lavoro storage. Per ciascuna dose le letture sommate dei membri sono quattro in meno di quelle MD, con quattro fusioni. Gli IRQ 67 di sym53c8xx includono il supporto della fixture e l'intera esecuzione del lettore, con limiti diversi dai contatori interni. L'altro controller, IRQ 66, registra 5–6 eventi. Sul 7042 restano da misurare taglie, settori, comandi, IRQ e descrittori EDMA. Un IRQ può coprire più eventi.

**Due lettori.** File distinti da 8 MiB, primo processo a passi da 1 MiB e secondo a passi da 64 KiB, partenze vicine. Il secondo passa da 30,58/31,84 a 34,77/35,99 MiB/s. Il massimo passa da 13,63/14,66 a 12,52/10,36 ms. Il p95 da 7,14/8,52 a 7,18/7,36 ms. B conserva un p95 inferiore a C nelle due prove. Non c'è un vincitore per tutti i criteri. I due lettori condividono contatori in intervalli sovrapposti.

**Rischio di estensione.** In [MEM-04C](mem04c.md) la residenza di 24 MiB letti una volta crolla dopo scansioni da 96 o 128 MiB sul guest da 96 MiB. Resta completa con 192 MiB. Una lettura incompleta può anticipare pagine inutili. Per la prossima finestra fisica con A e B selezionare il confronto originale, N256 e N256 con solo readahead MD temporaneo. Escludere variazioni su membri o TCP. Verificare identità e valore iniziale, ripristino anche su interruzione, stessi settori e file, ordine inverso e pause del secondo lettore. Confrontare anche letture brevi, Range e residenza prima del riuso. Non rendere persistente il valore in base al solo guadagno sequenziale.

## Dove si separano lettura e consegna?

Il [readahead nativo](https://github.com/gregkh/linux/blob/v6.12.119/mm/readahead.c#L522-L534) può superare la finestra se la richiesta e io_pages lo consentono. Con N256 a freddo su 8 MiB allineati e readahead da 128 KiB, 32 READ RPC producono rispettivamente 128, 64, 32, 32 ingressi in do_splice_read con P16, P32, P64, P128. Nel primo passaggio sincrono di ctrl64 il contatore registra 64 pagine richieste. A P128 con N512 osserviamo 16 letture MD e 16 passaggi. L'attore NFSD raccoglie riferimenti per SunRPC. Non passa attraverso i 16 vettori di splice_to_socket.

Per Lighttpd 1.4.81 un header da 253 B consuma parte del budget iniziale di 262.144 B. Restano 261.891 B e il secondo invio parte a 3.843 modulo 4.096. Ogni turno centrale attraversa 65 pagine. [HTTP-ALIGN](https://github.com/LoreXaI/Revival-OS/tree/c2f972f26c78600b68a7329b1bb7303a0728f1bc/tools/kirkwood-sim/opt02/http) riduce il budget del turno affinché il primo invio file valga 258.048 B. Ridurre soltanto il conteggio di sendfile permette al ciclo di riutilizzare subito il resto. Il filtro conserva il limite di equità e scarta le code che richiederebbero un turno in più nel caso ideale.

| Caso | P16 | P32 | P64 | P128 | Chiamate socket | MSG_MORE |
|---|---:|---:|---:|---:|---:|---:|
| 4 MiB ETH-06, minimo geometrico | 80 | 48 | 32 | 17 | — | — |
| 4 MiB allineato, minimo geometrico | 65 | 33 | 17 | 17 | — | — |
| 8 MiB REF, ingressi misurati | 160 | 96 | 64 | 33 | 160 | 127 |
| 8 MiB allineato, ingressi misurati | 129 | 65 | 33 | 33 | 129 | 96 |

Su 8 MiB restano 33 invocazioni dirette. I vettori presentati passano da 2.080 a 2.048. Il [lotto da 16 vettori](https://github.com/gregkh/linux/blob/v6.12.119/fs/splice.c#L802-L900) rimane invariato. Si separano dimensione letta e lavoro sul socket, senza imporre una pausa fra due invii.

Senza sonde interne, nei due ordini, REF a freddo passa da 99,14/99,15 a 110,45/104,02 MiB/s con P64. Con P64, ALIGN dà 102,08/107,05 MiB/s. Il vantaggio cambia segno. Il lettore rallentato resta fra 24,0 e 24,8 MiB/s con pause imposte. Alla chiusura dopo 64 KiB, P64 e ALIGN mostrano 4.592 settori letti in entrambi gli ordini, compreso il margine di 100 ms. Il GET successivo riesce. Nel test separato in QEMU user un primo ritorno da 8.191 B annulla il vantaggio geometrico. Conservare Lighttpd invariato.

Il controllo di ReadyMedia 1.3.3 riesegue il corpo di send_file su socket locale, sedici risultati storici riprodotti. L'invio intero da 4 MiB entra in una sola chiamata positiva. Il limite di 65.536 B riguarda il ripiego su read/write. Resta ignota la frequenza del ripiego nel demone in servizio. Il listener di laboratorio è isolato. TLS, autenticazione e dashboard restano invariati.

**Controllo di ritorno della pipe.** In veto64 un processo senza privilegi chiede 256, 64 e 256 KiB sullo stesso task. Con massimo 64 KiB il rifiuto lascia nove passaggi e dati integri. Con crescita permessa ne servono tre, sempre con nove chiamate socket. Verificati anche la copia su file e il passaggio da quattro a un riempimento con pipe esplicita e F_SETPIPE_SZ. La capacità aggiuntiva resta contabilizzata fino al rilascio, anche quando il limite operativo torna a 16 slot. Nessuna prova esaustiva in pressione di memoria. Il [precedente del 2023](https://lkml.iu.edu/hypermail/linux/kernel/2310.2/08647.html) con O_DSYNC fra file non stima il costo verso TCP.

## Il MAC può separare nel tempo le consegne?

[ETH-06 85](evidence/eth06/t0-85-v1/observed.json) conserva nella finestra TX singola 1.302 SKB, 1.096 TSO, 23.621 segmenti TSO e 48.080 descrittori su 32 MiB. Il turno non misura l'intervallo al filo. Con MSG_MORE TCP può riaggregare i lotti consecutivi. [SIM-07C](sim07c.md) e [MEM-04B](mem04b.md) motivano la separazione fra domanda, code, tempi al ricevitore e lavoro completato.

Il [kit HW-TX](https://github.com/LoreXaI/Revival-OS/tree/c2f972f26c78600b68a7329b1bb7303a0728f1bc/tools/kirkwood-sim/opt02/tx) incrocia i registri descritti nel HAL con il driver e il manuale del 6281. Il driver distingue tre esiti del rilevamento per porta. Manca l'attestazione del layout e dell'addebito sul 6282. Nessun accesso MMIO. Il modello include 64 sensibilità aggregate e 54 casi per trama con ricarica durante il trasferimento. A TCLK 200 MHz, offerta di 90 MiB/s e lotti da 256 KiB, una porta ipotetica a 900 Mbit/s con capacità 16 KiB accorcia il treno massimo da 262.144 a 140.456 B senza allungare gli 88,88 ms del trasferimento. Con domanda continua, invece, il tempo aumenta da 71,30 a 79,09 ms. Ridurre soltanto la capacità a 1 Gbit/s può essere inefficace.

Il passo mediano del ricevitore di [PHY-01](evidence/phy01/v3/clock.json) su 16 trame piene è 192,471 µs, inferiore ai 196,864 µs del modello al filo. I tre salti da 9, 9 e 12 MSS in [ETH-06 94](evidence/eth06/physical-94-v1/igb.json) appartengono allo stesso episodio. Non dedurre perdite o periodicità del MAC da questi confronti. Rinviare la discriminazione ad ASYM-01. Nessuna variazione al driver.

## Come si riproducono le conclusioni?

[Osservazioni filtrate](evidence/opt02/v1/records.json) · [Risultati per dose](evidence/opt02/v1/results.json) · [Manifesto](evidence/opt02/v1/manifest.json) · [Impronte](evidence/opt02/v1/SHA256SUMS.txt)

Da tools/kirkwood-sim/opt02 eseguire `bash check.sh` senza rete. Le 253 dosi comprendono anche interruzioni volontarie e controlli funzionali. I 22 avvii completano i controlli del modulo LDMIA-U, check e repair, riassemblaggio e verifica ext4. I dati originali restano nel deposito privato. Il ramo del simulatore conserva il kit. La candidata a 8c18797 e il successivo b91e2f8 hanno lo stesso script NFS e nessuna differenza in buildroot. Nessun risultato del loopback dimostra una velocità sul Feroceon.
