# Quando l'asimmetria del peer occupa il core del NAS?

Una coda più grande offre tempo durante una perturbazione finita. Aggregare il lavoro invece può cambiare il numero di operazioni. [rings.py](rings.py) e [service.py](service.py) separano questi effetti. L'analisi usa scenari di sensibilità. Non riapplica la validazione di ETH-06 e non identifica il costo dei singoli eventi sulla 96. Unità intere ns nei modelli, B per memoria e dose, MiB/s per il servizio. [Piano e limiti](PLAN.md) e [riserva](PROFILES.md).

## Quale tratto propaga la raffica?

Riuso del [modello G13](../sim07c/ackclock.py), 42 casi virtuali. Collegamento diretto Gigabit, arrivo serializzato, DMA, ring del peer, rilascio, servizio, invio e ritorno ACK, riapertura del credito del NAS. Periodi da 16 a 256 µs, credito 8 o 32 MSS e tre disponibilità dei dati sul mittente. Non simulare la NIC del peer col MAC del NAS. I circa 192 µs sono un riferimento del Ryzen prima di GRO. Il PC collegato direttamente nell'archivio i3 dimostra che un intermediario non è necessario alle repliche RX da 376 B. Non disponiamo di un'identificazione indipendente del suo periodo.

A credito 32 e dati pronti, 16 / 192 / 256 µs danno un massimo di 2 / 16 / 22 MSS rilasciati da un ACK e 3 / 16 / 22 possibilità di invio nei 20 µs dopo l'avvio. Con produzione ogni 20 µs i rilasci diventano 1 / 10 / 13 e il massimo di invio resta 2 in tutti i casi. Con 350 µs entrambi scendono a uno. Si attenua la risposta del mittente se non esiste lavoro pronto. I gruppi non occupano lo stesso intervallo sul collegamento. Sul NAS H3 la granularità del timer ordinario è 10 ms, nessuna proposta di pacing software a 192 µs.

## Quanto assorbono i descrittori?

160 contrasti da [F6](../qk01/eth06/f6_napi.py) sullo stesso simulatore a eventi. Dose 512 KiB, otto offerte da 64 KiB, 64 MiB/s per porta. Seconda porta sincrona a dose complessiva invariata. Prezzo medio di sviluppo. Simulazione seriale con ripristino degli override a ogni caso. Riferimento C2, quote TX, RX e refill 64, turno 16. Timer RX 125, 250 o 500 µs, anche per gli ACK in arrivo nei casi TX. Variazioni di peso NAPI o di credito refill a 32, ampiezza TSO ipotetica 8 o 32. Il budget di rifornimento limita i tentativi nel poll, distinto dal lotto dell'allocatore trattato in [MEM-01](LEGACY.md). Il contatore refill_full di F6 è omesso quando la quota si discosta da 64. La validità TX esclude il raggiungimento dello stop dipendente dalla capacità, perché il produttore F6 non emula tutto il controllo stop/wake. Il massimo RX di F6 è il numero di descrittori ricevuti nel modello, distinto dalle pagine ancora dello stack e dai buchi da rifornire.

- Senza sospensione, RX singolo 250 µs, 128, 256 e 512 posti danno lo stesso picco di 21 e 2,357 ms di CPU rete. A 128 posti e periodi 125 / 250 / 500, IRQ di porta 88 / 96 / 76 e p95 dei dati 603 / 807 / 1.053 µs. Non presumere monotonia, il ritorno degli ACK usa anche il verso opposto.
- A 4 ms di blocco del core il ring da 128 perde 56 frame. Con 256 o 512 nessuno, picco 184 e p95 4,362 ms. A 256 il peso 32 o il refill 32 porta i poll da 72 a 74, con CPU rete da 2,2206 a 2,2219 oppure 2,2207 ms. A 8 ms perdite 240 / 112 / 0. Solo il terzo caso consegna tutto, con p95 8,570 ms e 2,380 ms di svuotamento oltre l'orizzonte. Il minor costo dei casi che perdono dati è escluso.
- TX singolo a 250 µs senza blocco del core, ring 512 o 1.024 e gruppi TSO da 8, stesso picco 92. A 32, CPU rete 2,020 → 1,865 ms, IRQ 56 → 32, p95 684 → 697 µs. I descrittori di payload rimangono nel modello. Non disabilitare TSO né aumentare i segmenti per SKB in produzione sulla base del solo contrasto.
- Ogni caso riporta DMA e sovrapposizione. La CPU di rete è IRQ più NAPI più task attribuiti, dedotto il blocco imposto. Non sommare DMA o tempo trascorso. Prova di limite separata con 46 arrivi e 40 rilasci per periodo su 256 periodi, nessuna TCP. Con 128 / 256 / 512 posti, scarti 1.448 / 1.320 / 1.064 e altri 3 / 6 / 12 periodi di drenaggio. A 46 rilasci nessuno scarto. Qui 1.448 è un conteggio casuale, non la lunghezza di un segmento.

## Quando acquistare uno slot di lavoro?

Lo scenario di servizio riusa [i prezzi SIM-07](../sim07/network.py) e la [geometria AF_ALG](../qk01/mem03/socket/utility.py). Le domande includono un profilo a intervalli brevi, desktop con periodo rappresentativo fisso, workstation a profondità 4, backup NFS, video periodico, notebook con pause, medesima workstation con capacità del percorso ridotta a un quarto durante una fase, coppie concorrenti e otto flussi intermittenti. Il profilo variabile è un controllo di percorso, senza MAC radio. L'adattamento del peer è esplorato per livelli, senza imitare il regolatore di una NIC. Le classi non identificano prodotti. Il modello aggregato non riproduce i dettagli dei singoli SKB del guest.

Ogni connessione può preparare un messaggio alla volta, quindi liberare il produttore mentre il motore autonomo, la rete e il ricevitore procedono. Il modello FIFO rilascia lo slot solo all'ACK finale. First e p95 usano il riscontro dell'unità logica, first_data usa la fine della prima unità da 64 KiB sul percorso. I 16 traguardi common sono i tempi dall'origine per i MiB interi confermati. L'occupazione integrata è verificata con la somma byte × durata dei singoli proprietari. cap=0 disabilita l'anticipo mantenendo il riferimento di una richiesta per flusso. Il costo del buffer è una riserva logica, non si somma automaticamente all'addebito del socket.

**Correzione dopo controverifica.** Nella prima versione 6bd68ed la preparazione NFS senza crittografia poteva attendere CESA occupata da SMB. Nella versione finale salta il motore. Con backup NFS sulla seconda porta a 50 ms il primo dato arriva dopo 1,156 ms sia da solo sia durante CESA, contro 26,284 ms erronei prima. I casi misti sono riesami di sviluppo. I profili riservati non costituiscono una validazione del silicio.

| Caso, prezzo base | Banda utile completa, uno → due slot | Che cosa limita il vantaggio |
| --- | --- | --- |
| Desktop QD1 | 12,60 → 12,60 | Nessuna seconda operazione |
| Richieste ravvicinate | 12,62 → 21,35 | Prezzo sintetico di un motore autonomo |
| Workstation | 12,61 → 21,43 | Picco 1 → 2 MiB. A quattro slot picco 3 e banda 21,51 |
| Backup NFS | 40,16 → 40,16 | Ultimo ACK 256 → 147 ms, resta il lavoro di fondo |
| Video / otto intermittenti | 8,20 / 5,57 invariati | Profondità uno |
| Notebook / percorso variabile | 11,33 → 17,98 / 11,30 → 20,34 | Stalli imposti e disponibilità del percorso |
| Workstation e backup, stessa porta | 24,96 → 40,22 | Il backup finisce a 771 ms invece di 561 |
| Due porte sfalsate | 25,01 → 40,03 | Il backup finisce a 766 ms invece di 488 |
| Notebook e backup | 22,55 → 33,27 | Il backup passa da 436 a 491 ms |

Il flag interest applica la guardia predefinita, non protegge l'ultimo byte del concorrente. **Veto alla generalizzazione** anche se la guardia passa ma un utente perde servizio. Nella workstation il p95 delle richieste di fondo passa da 2,523 a 3,012 ms, il progresso della manutenzione a 200 ms da 100 a 99. A blocchi non interrompibili da 256 KiB il p95 sale a 11,275 ms. Al prezzo alto l'anticipo della workstation perde la guardia. Senza motore autonomo il guadagno relativo scende al 9,26%, rimane la sovrapposizione con la rete.

Nel caso a due slot della workstation, CPU totale invariata 44,174 ms/MiB. Un risparmio ipotetico di 4 ms/MiB nel worker la porta a 40,174 e la banda da 21,425 a 23,053 MiB/s. Se lo stesso lavoro è eseguito nello stesso ordine da un'altra funzione dello stesso core, il riferimento resta invariato per costruzione. Se invece va recuperato in serie dopo l'ultimo evento, i 64 ms dovuti riducono la banda a 21,107. Questo è un limite di sensibilità, non la valutazione cronometrica di S1. Su 49 MiB il riuso per messaggio eviterebbe 784 coppie accept/close a 1 MiB e 832 a 8 MiB. I passaggi send/recv rimangono 1.764 e 1.692. Non assegnare alle chiamate eliminate il risparmio ipotetico.
