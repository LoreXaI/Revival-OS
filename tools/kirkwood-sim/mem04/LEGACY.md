# MEM-04 · Quando ritornano le pagine RX di MEM-01?

## Attese fissate prima del ricalcolo

Riesame di sviluppo. Le ipotesi e gli esiti pubblicati a [29214f1](https://github.com/LoreXaI/Revival-OS/tree/29214f170259a58575da8ffac3a038b355db3cd1/tools/kirkwood-sim/mem01) sono già noti. Nessun nuovo campione di validazione. Riusare il [piano](PLAN.md) e [l'addendum](ADDENDUM.md). Riferimento Metodo 1.1 di main 6e61704, simulatore 6bd68ed.

- Riprendere tutti i file MEM-01 e controllare l'indice privato prima dei calcoli. Verificare anche la distinta M1 originale e le esclusioni. A lavoro incompleto arrestare il confronto economico sulla coppia. Non eliminare le righe sfavorevoli.
- Ricalcolare sulle 75 tracce sintetiche HYBRID le guardie contro R0 e il vantaggio rispetto a R1. Ricostruire per tutte le 146 configurazioni il miglior caso ex post, le parità e le sensibilità. Confrontare anche le alternative a soglia o capacità fissa su **intersezioni ammesse**. Ci aspettiamo che il primato dipenda dalla vita delle pagine e dai prezzi. Nessuna ipotesi sulla frequenza fisica di ciascun profilo.
- Costruire una contabilità indipendente per R2 a pagina intera senza copia o pressione. Conservare il numero di pagine a ogni passaggio e al drenaggio. Verificare il salto 31 → 32 posti, il controllo 15 → 16 restituzioni e il confine 78 → 79. Diminuendo il lotto di nuove pagine prevediamo di ridurre il residuo in alcuni casi, con possibile aumento delle richieste di allocazione. La garanzia per 79 posti può decadere con rilasci concentrati da più poll. Verificare controesempi a parità di vita media.
- Confrontare il risultato con i contatori fisici che distinguono testa SKB e pagina. Tenere separati i cicli dei due estremi TCP. Una coincidenza numerica con i lotti di ricezione del peer non prova l'uso del Page Pool sul NAS.

## Come riprodurre

Da `tools/kirkwood-sim`, Python 3.11 o successivo e Git completo con gli oggetti del [laboratorio archiviato](https://github.com/LoreXaI/Revival-OS/blob/29214f170259a58575da8ffac3a038b355db3cd1/tools/kirkwood-sim/mem01/REPLAY.md). Nessun fetch automatico. I comandi leggono gli ingressi senza avviare guest o accedere al NAS.

```bash
python3 -B -m unittest -v mem04.test_legacy
python3 -B -m mem04.legacy --public
python3 -B -m mem04.legacy --archive "$L/kirkwood-sim/mem01-emFBKLfI" |
    cmp - "$L/mem-04/legacy/legacy.json"
```

`L` indica la radice privata dei risultati. `legacy.report()` la risolve dalla directory Git comune di questo PC. In un altro clone passare la directory radice di MEM-01 con `--archive`. L'indice [FILES.sha256](https://github.com/LoreXaI/Revival-OS/blob/29214f170259a58575da8ffac3a038b355db3cd1/tools/kirkwood-sim/mem01/results/FILES.sha256) copre i 64 file originali, comprese le righe analitiche. Il replay completo li richiede tutti. La modalità pubblica legge in memoria i 141 file del sottoalbero, ripete i contrasti indipendenti sui lotti e recupera le evidenze fisiche da questa wiki. Il test privato viene saltato se manca l'archivio. Sul PC di laboratorio sono passati otto test su otto con tutti gli ingressi.

Il blocco privato verifica per prima cosa i digest, poi la struttura, la conservazione dei mapping e delle durate di possesso di M1 e le guardie per ciascun prezzo. Per HYBRID riusa soltanto la funzione che genera gli stimoli di [hybrid.py](https://github.com/LoreXaI/Revival-OS/blob/29214f170259a58575da8ffac3a038b355db3cd1/tools/kirkwood-sim/mem01/hybrid.py), dopo verifica del digest. Il manifesto originale vincola il testo di HYBRID.md a `201750c`, prima dell'aggiunta degli esiti a `29214f1`. I 75 hash degli ingressi coincidono. Si ricalcolano scelte di copia a parità di lunghezze, prezzi incrementali, bilanci di sync, ammissioni, vincitori e parità sui risultati originali. Il nuovo modello riproduce da zero il flusso di pagine di R2 su 675 celle. I tempi delle altre varianti sono quelli archiviati. Nessuna nuova esecuzione dei vecchi test ARM, riserva intatta.

## Perimetro storico e proprietà dei buffer

[MEM-01](https://github.com/LoreXaI/Revival-OS/blob/29214f170259a58575da8ffac3a038b355db3cd1/tools/kirkwood-sim/mem01/README.md) parte da C2 64/64/64. [Driver e layout](https://github.com/LoreXaI/Revival-OS/blob/29214f170259a58575da8ffac3a038b355db3cd1/tools/kirkwood-sim/mem01/driver/README.md) separano R0 storico, H con guardie e varianti alternative. Il bilancio di chiusura del modello assume un rilascio sicuro anche per il controllo. R0 storico aveva lacune su errori di mapping e smontaggio. I prototipi non vanno applicati in serie o trasferiti alla 96 senza verificare H3 e riarmo.

| Ramo | Che cosa occupa memoria | Lavoro ancora necessario |
| --- | --- | --- |
| R0 e R1 | Frammento da 1.824 B e testa SKB arrotondata a 192 B. Un superstite può trattenere un blocco di ordine 3. | R1 usa l'allocatore NAPI nella softirq ordinaria. Un map e un unmap a frame. R1B anticipa il controllo di contesto fuori dal ciclo. Nel disassemblato +6 parole eseguite con una unità, −99 con sedici. Nessuna conversione diretta in cicli. |
| R2 | Page Pool per coda. 128 descrittori iniziali, cache locale fino a 128 e coda distinta dei ritorni. Carica iniziale allo stack 4.288 B. | Mapping persistente di pagina e sync dati da 1.536 B per direzione a offset 32. R2T isola il mapping transitorio, mantenendo la geometria. |
| R3 e R3C | Copia selettiva dopo il DMA in frammenti da 1 KiB, carica iniziale 1.216 B. Taglio fisso 128 B nel primo R3, variabile nel confronto ibrido. | Attendere la proprietà CPU, sincronizzare e validare prima di usare la lunghezza L2, byte_cnt meno 6. Se la copia fallisce si tenta il prestito ordinario. Se manca la testa, contabilizzare lo scarto e restituire la pagina una sola volta. |
| R4 e R4C | Due metà per pagina, carica iniziale 2.240 B. R4C aggiunge il taglio. | Sync di 2.048 B per testa verso la CPU e 4.096 B per pagina al dispositivo. Il rilascio dell'ultima metà e la rimozione del riferimento residuo dell'allocatore determinano il riuso. |

Il descrittore pubblicato appartiene al dispositivo. Dopo la consegna, cloni, GRO e lettore possono prolungare il possesso. Il riciclo diretto richiede contesto valido ed esclusività. In altri casi il ritorno segue la coda o la liberazione. Con budget NAPI nullo evitare RX e Page Pool. In chiusura fermare la ricezione, ritirare i descrittori, attendere il rilascio dei riferimenti anche dopo il ritorno della distruzione asincrona. Conservare controlli sul mapping fallito, barriere, sincronizzazioni e vincoli di isolamento. Su ARM non coerente i byte richiesti alla sincronizzazione non misurano il traffico sul bus. Il percorso di ripiego del prototipo è H quando creazione del pool o geometria falliscono.

## Quanto cambia il risultato sulle stesse tracce?

M1 comprende 360 sequenze × 29 configurazioni, 10.440 celle. Controlli ammessi a prezzo centrale 204/210 in sviluppo, 90/90 in validazione e 51/60 nella riserva. R1 copre le stesse 345 sequenze di R0. Con 64 posti R2 ne copre 32, R2T 34 e R3 93. La riserva è letta soltanto per ricostruire il risultato storico. I punti di memoria iniziale, picco, fine osservazione, riposo dopo i ritorni e chiusura non sono intercambiabili.

[HYBRID](https://github.com/LoreXaI/Revival-OS/blob/29214f170259a58575da8ffac3a038b355db3cd1/tools/kirkwood-sim/mem01/HYBRID.md) è un'altra matrice. Cinque famiglie, cinque profili di durata e tre condizioni di disponibilità danno 75 tracce. Per ognuna si confrontano R0, R1 e due geometrie × nove capacità × otto tagli inclusa copia spenta. I 10.950 casi corrispondono a 9.564 valutazioni distinte per scelta sulle lunghezze offerte, più 17 controlli di equivalenza. Deduplicando erroneamente per semplice identità di esito nella stessa geometria, capacità e modalità di copia si perderebbero altre 18 valutazioni, tutte sulla 17000114 esclusa. Le altre esclusioni dei controlli sono 17000109, 17000314 e 17000414.

Guardie ricostruite rispetto a R0 per servizio, pari pacchetti e byte, memoria differenziale di picco entro 512 KiB e a riposo entro 384 KiB, p95, p99, massimo del poll e latenza RX entro il maggiore fra +10% e +10 µs, rispetto della finestra di lavoro. Le esclusioni possono sovrapporsi. I prezzi rappresentano un'ipotesi sui costi locali. La selezione col senno di poi vede la traccia intera e risolve i pari merito nell'ordine del manifesto.

| Prezzi HYBRID | R1 | R2 | R3C | R4 | R4C | Massima copertura di una configurazione Page Pool |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Centrali | 40 | 19 | 2 | 10 | 0 | 30/71 |
| Ottimistici sui frammenti | 32 | 7 | 0 | 31 | 1 | 31/71 |
| Copia e rilasci più cari | 41 | 20 | 1 | 9 | 0 | 30/71 |

Nessuna configurazione di pool copre tutte le tracce. Le vittorie centrali della copia riguardano 17000013, 65 frame copiati su 157 con soglia 64 B e sei soluzioni a pari costo, e 17000014, 153 su 153 con soglia 96 B e 54 soluzioni a pari costo. Non identificano una soglia univoca. Nei 15 casi di restituzione immediata R2/64 supera R1 15 volte con risparmio medio del 15,26%. È il caso favorevole da mettere alla prova, con distribuzione fisica delle durate ancora ignota.

| A → B, prezzi centrali | Solo A | Solo B | Entrambi | Nessuno | B meno caro / pari nei comuni | Variazione media del costo di B su A nei comuni |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| R2/64 → R3C/64 taglio 96 B | 0 | 12 | 18 | 41 | 0 / 0 | +9,878% |
| R2/64 → R4/64 | 11 | 14 | 7 | 39 | 0 / 0 | +7,392% |
| R4/64 → R4C/64 taglio 96 B | 2 | 0 | 19 | 50 | 1 / 0 | +7,468% |
| R2/32 → R2/64 | 3 | 7 | 11 | 50 | 5 / 6 | −3,266% |
| R2/16 → R2/32 | 0 | 2 | 12 | 57 | 8 / 4 | −5,816% |

Il JSON usa il segno del risparmio, 100 × (1 − B/A) per traccia. La tabella usa la variazione di costo. Il primo contrasto recupera 12 casi e peggiora il costo in tutti i 18 comuni. Il quarto perde tre ammissioni aumentando capacità. Sarebbe fuorviante confrontare le medie su due insiemi diversi.

## Perché una coda più grande può respingere più pagine?

Il modello indipendente conserva soltanto contatori cumulativi e date dell'ultimo rilascio. Riproduce [ptr_ring in Linux 6.12.119](https://github.com/gregkh/linux/blob/v6.12.119/include/linux/ptr_ring.h#L260-L288) con [lotto ARM32](https://github.com/gregkh/linux/blob/v6.12.119/include/linux/ptr_ring.h#L475-L485) di 16 da 32 posti in su, altrimenti uno. Se C è la capienza, T il numero cumulativo di prelievi e B il lotto, gli slot consumati ancora indisponibili sono (T mod C) mod B. A fine giro l'invalidazione è obbligatoria. Questi slot non trattengono pagine. Prima e dopo ogni refill devono coincidere pagine iniziali più nuovi mapping meno ritorni respinti e somma di pagine DMA, trattenute, locali e nella coda logica.

Concordano i campi controllati di 90 doppi gruppi, 220 serie di durata diversa, 324 casi con rilasci simultanei o dispersi e 675 R2 della matrice ibrida, anche sotto il tetto di pagine. Il confronto non usa i prezzi. Non ricostruisce i picchi SLUB né il tempo del poll.

| Gruppi immediati | Posti | Lotto nuove pagine | Ritorni respinti | Nuovi mapping | Residuo cache locale |
| --- | ---: | ---: | ---: | ---: | ---: |
| 15 + 31 | 31 | 64 | 0 | 0 | 0 |
| 15 + 31 | 32 | 64 | 14 | 64 | 50 |
| 15 + 31 | 32 | 16 | 14 | 16 | 2 |
| 16 + 31 | 32 | 64 | 0 | 0 | 0 |
| 15 + 64 | 78 | 64 | 1 | 64 | 63 |
| 15 + 64 | 79 | 64 | 0 | 0 | 0 |

Il lotto ridotto nel secondo confronto risparmia 48 pagine, 192 KiB di dati, senza risolvere i 14 rifiuti. Con 15 + 64 a 32 posti richiede tre chiamate di approvvigionamento invece di una. I 79 posti bastano per gruppi immediati di massimo 64, coda e cache inizialmente vuote, senza altre restituzioni o rifiuti. Ogni gruppo lascia al più 15 slot ritirati. Verificate anche tutte le 4.096 coppie da 1 a 64.

**Controesempio a parità di durate.** Due poll da 64 distanti 1 ms, 79 posti e lotto 64. Ritardare il primo gruppo di 1 ms e restituire subito il secondo concentra 128 restituzioni. Si respingono 49 pagine e al riposo ne restano 143. Scambiando le due durate, zero rifiuti e 192 pagine al riposo. Entrambi servono 128 frame senza scarti con 64 riusi, 64 map, 128 sync CPU e 192 sync dispositivo. Il minor residuo nel primo caso deriva dalle liberazioni forzate. Un ritorno respinto non equivale a perdere la trama. Il secondo caso ha ancora 64 pagine trattenute dopo l'ultimo poll, perciò serve misurare anche il drenaggio.

Nel [pannello a frammenti](https://github.com/LoreXaI/Revival-OS/blob/29214f170259a58575da8ffac3a038b355db3cd1/tools/kirkwood-sim/mem01/frag/panel.json) 768 ACK immediati portano il picco dati da 128 a 64 pagine passando da R2 a R4. In ogni verso le lunghezze richieste per sync passano da 1.179.648 a 1.572.864 B. Raggruppare o alternare le metà lente a 4,2 ms sposta il picco R4 da 192 a 256 pagine. R4C rimane a 144. Anche qui una vita media da sola non determina l'occupazione.

## Che cosa sappiamo sul silicio?

- [ETH-06 F6](../../../wiki/docs/testing/eth06-f6.md) distingue i vantaggi del processo RX con R1, da 1,07 a 10,34% secondo porta e selettore TX, dal costo globale ignoto. Nei [sette casi della 94](../../../wiki/docs/testing/evidence/eth06/char-94-v1/counts.json) i 5.352 tentativi TX includono 837 depositi e 4.515 fclone esclusi. RX registra 82.496 prelievi, 141 rifornimenti da 16 teste e 4.853 cambi pagina. Sono teste e pagine differenti. Senza identità non si può attribuire il prelievo alla porta che ha trasmesso.
- [SIM-07C](../../../wiki/docs/testing/sim07c-meccanismi.md) osserva una cadenza pre-GRO del peer compatibile con circa 192 µs. Nei [campioni delle 49 READ](../../../wiki/docs/testing/evidence/sim07c/v1/windows.json) del 94 ON, scala RX del PC pari a 10, il campo finestra scende 18 volte in 2.313 transizioni interne. Aggiungendo il precedente annuncio per ciascuna READ sono 19 in 2.362. Il bordo destro ACK + finestra scalata non arretra mai nelle coppie osservate. Nessuna estrapolazione ai vuoti tra READ. B2 è un altro GET con soli due campioni TCP. Si ritrovano 36.071 segmenti dati emessi, 35.545 lato PC, delta 526, un RTO e zero incremento di rwnd_limited. Questo non data la perdita né dimostra una causa nella memoria.
- Il numero 16 ricorre nel turno del driver, nel rifornimento delle teste, nel rilascio degli slot e nel raggruppamento osservato sul PC. Sono fenomeni separati. Per riaprire il Page Pool servono, a parità di servizio, durata fino all'ultimo riferimento, concentrazione dei ritorni per coda, disponibilità reale, costo dei sync e memoria dopo lo svuotamento. Le guardie storiche continuano a valere. Nessuna nuova prova fisica autorizzata.
