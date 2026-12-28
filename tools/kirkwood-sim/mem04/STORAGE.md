# MEM-04 · La scansione di un file espelle dati utili?

## Piano prima degli avvii

Metodo 1.1, main 6e61704, simulatore 8dccbd9. Dalla [prova ARM926 di SIM-07](../sim07/guest/README.md) riusare kernel Linux 6.12.119, DTB, compilatore, avvio senza rete e root sintetica in sola lettura. Il [confronto SIM-07](../../../wiki/docs/testing/sim07.md) includeva un file ext4 di residenza incerta e il controllo tmpfs. Qui osservare la cache del guest e i settori sul secondo dispositivo SCSI ext4 sacrificabile. Nessun servizio, RAID o dato della candidata. Due avvii con RAM nominale 96 MiB poi 192 MiB. La seconda serie verifica la trasferibilità a minore pressione senza cambiare il piano.

- Produrre dati deterministici e sincronizzarli. Prima di ogni finestra chiedere il rilascio delle sole pagine dei file di prova e controllare la residenza con mincore. Niente drop_caches. Arresto su errore, dimensione o contenuto difforme, mancato avvio o smontaggio. Verificare anche il dispositivo spento. Contare come fredda soltanto una lettura partita senza pagine residenti.
- Confrontare in ordine N S R D D R S N. N è Linux ordinario. S usa POSIX_FADV_SEQUENTIAL sullo scan, R NOREUSE, D DONTNEED su ogni MiB completo appena consumato del solo file di passaggio. Per tutte le varianti leggere 24 MiB da freddo e altri 24 da un nuovo descrittore, poi 128 MiB da un altro file, di nuovo 24 MiB del primo e infine gli ultimi 8 MiB del secondo. QD1, stesso buffer e confronto integrale dei byte. Il ritorno sullo scan misura un possibile danno al secondo lettore. Strumenti identici per tutti i casi.
- Ci si aspetta risparmio di letture sul secondo accesso, maggiore pressione a 96 MiB e minore residenza dello scan sotto D. La cache Linux potrebbe già proteggere il file caldo. D rischia di peggiorare il riuso dello scan. Nessuna previsione di beneficio per NOREUSE sulle read ordinarie. SEQUENTIAL può modificare il numero di richieste senza risparmiare settori.
- Per rivalutare il default richiedere meno settori complessivi in entrambi i confronti dello stesso ordine, vantaggio anche al riuso dei 24 MiB, assenza di regressioni di CPU e durata a dose intera. Distinguere il costo per fase dal risultato totale, segnalare variabilità fra estremi e la perdita di beneficio nella seconda serie. Nessuna stima di significatività da una coppia di finestre.
- A parte, sovrascrivere 8 MiB con fdatasync a ogni MiB oppure solo alla fine in ordine ABBA. Contabilizzare l'ultimo drenaggio, i settori scritti e la verifica a freddo. La sincronizzazione frequente può aumentare lavoro e attesa ma cambia la garanzia intermedia. Non sostituirla nei percorsi che la richiedono. Nessuna conclusione sulla persistenza a perdita di alimentazione.

## Risultati iniziali e ulteriore contrasto fissato prima dei nuovi avvii

A 96 MiB i 24 MiB letti due volte rimangono residenti dopo la scansione in tutti gli otto casi. D impone un nuovo accesso di 8 MiB alla coda. La residenza del primo file può dipendere dalla sua promozione dopo il secondo accesso. Spostare **soltanto** la seconda lettura dei 24 MiB subito dopo la scansione, lasciando invariati l'ordine degli interventi, i due livelli di RAM e la dose di 208 MiB per finestra. Si prevede che a 96 MiB N possa perdere parte del primo file letto una sola volta e D ne preservi di più, pagando sempre gli 8 MiB finali. A 192 MiB si attende una differenza minore di questa perdita. Confrontare le letture complessive e il primo riuso dopo lo scan. Se il primo accesso basta a proteggere il file, registrare il controesempio. La parte di scrittura resta identica come controllo. Il primo piano resta immutato.

## Confronto finale a parità di dose

**Conservare la cache Linux come riferimento.** Il riuso prima dello scan cambia il segno del confronto con DONTNEED. Per letture sequenziali vere, valutare SEQUENTIAL come intervento locale sul descrittore del lettore. Non aggiungere una riserva fissa o un rilascio indiscriminato. Nessuna delle varianti soddisfa il criterio congiunto di minori letture sia totali sia al riuso e assenza di regressioni di costo in entrambe le coppie.

Quattro avvii di Linux 6.12.119-arm926-md-lab su QEMU VersatilePB, una CPU ARM926, 100 Hz, nessuna NIC e nessuno swap. MemTotal 89.536 o 186.976 KiB. La radice sintetica da 8 MiB è in sola lettura. Il secondo disco SCSI virtuale da 224 MiB usa ext4 con journal, blocchi da 4 KiB, noatime e cache QEMU writeback. Nessun dispositivo del NAS, server SMB, attività MD o collegamento in rete. Il confronto isola il percorso buffered del guest. I byte di sdb indicano richieste al dispositivo virtuale, senza indicare quante letture si ripetono sul disco dell'host o sul RAID fisico.

### Quali letture evita la cache?

Ogni avvio contiene otto finestre ordinate N S R D D R S N. Due osservazioni per politica. Le letture logiche per finestra sono 208 MiB con blocchi da 128 KiB controllati per intero. Il file condiviso è riaperto su descrittori distinti nello stesso processo. In ogni finestra l'accesso freddo richiede 24 MiB a sdb, il caldo immediatamente successivo alla lettura dello stesso file zero, lo scan 128 MiB. Cambiano la prima lettura del file condiviso dopo lo scan e il riuso della coda da 8 MiB dello scan.

| RAM e ordine | Residenti del file condiviso dopo scan con N / D, MiB | Letture totali con N / S / R / D, MiB | Operazioni di lettura dello scan N / S |
|---|---:|---:|---:|
| 96, due letture prima | 24 / 24 | 152 / 152 / 152 / 160 | 1.026 / 512 |
| 192, due letture prima | 24 / 24 | 152 / 152 / 152 / 160 | 1.024 / 512 |
| 96, una lettura prima | 0 / 24 | 176 / 176 / 176 / 160 | 1.024 / 515–517 |
| 192, una lettura prima | 24 / 24 | 152 / 152 / 152 / 160 | 1.024 / 512 |

D lascia zero pagine dello scan subito dopo la lettura, contro circa 53–56 MiB per N a 96 MiB nel primo ordine e tutti i 128 MiB a 192 MiB. Il lettore della coda paga sempre 8 MiB con D. Solo nel caso 96 con una lettura precedente il vantaggio di 24 MiB sul file condiviso supera questa perdita. Il saldo sarebbe nullo se andassero persi 24 MiB di riuso dello scan a parità di ogni altro effetto. D agisce sulla cache comune del file e può penalizzare altri lettori. Non applicarlo a file di uso ignoto, dati sporchi o oggetti condivisi senza un'analisi di tutti i lettori.

Con N il controllo mincore e il delta settori convergono su un effetto di ordine. Il secondo accesso anticipato è compatibile con promozione delle pagine. Non si traccia il movimento di ciascuna pagina fra liste del kernel. Nessun guadagno di settori con R. Nella sorgente di riferimento [fadvise.c](https://github.com/gregkh/linux/blob/v6.12.119/mm/fadvise.c#L79-L148) imposta il flag NOREUSE e raddoppia la finestra di readahead con SEQUENTIAL. Il controllo [vma_has_recency](https://github.com/gregkh/linux/blob/v6.12.119/include/linux/mm_inline.h#L595-L605) riguarda una VMA. Qui si legge con read. La [documentazione di posix_fadvise](https://man7.org/linux/man-pages/man2/posix_fadvise.2.html) descrive suggerimenti al kernel e i limiti per pagine parziali o sporche. L'esito riguarda i file puliti e gli accessi osservati.

### Quanto lavoro rimane?

I numeri seguenti sono mediane di due finestre. La durata netta somma le cinque fasi da apertura a chiusura, includendo letture, confronto integrale, consigli ed eventuali tempi di blocco. Le sonde di bordo sono escluse da questa durata. Le coppie confrontano ciascuna variante con il riferimento nella stessa metà della serie.

| RAM e ordine | Durata netta N / S / D, ms | CPU processo N / S / D, ms | Tick occupati guest N / S / D |
|---|---:|---:|---:|
| 96, due prima | 1.558 / 1.451 / 1.554 | 1.490 / 1.390 / 1.549 | 176 / 165,5 / 173,5 |
| 192, due prima | 1.455 / 1.399 / 1.575 | 1.452 / 1.398 / 1.570 | 167,5 / 162 / 176 |
| 96, una prima | 1.661 / 1.570 / 1.559 | 1.561 / 1.465 / 1.554 | 188 / 178,5 / 174 |
| 192, una prima | 1.441 / 1.373 / 1.554 | 1.440 / 1.372 / 1.548 | 168 / 161 / 174 |

S riduce in tutti gli otto incroci la CPU di processo del 2,67–7,28%, i tick occupati del guest del 2,37–6,29% e la durata netta del 2,82–7,23%. Tuttavia il p95 degli intervalli a MiB con sonde peggiora in quattro incroci e il massimo interno alle fasi cresce fino al 52,64% in uno di essi. Nessuna pausa di 500 ms. Ripetizioni sullo stesso avvio e host anche impegnato da altre prove limitano il giudizio sui tempi. La riduzione delle operazioni a parità di byte merita una verifica per scansioni integrali in copia locale, backup o lettura sequenziale di media. Letture sparse, arresto anticipato, servizi cifrati, sendfile e lettori realmente simultanei restano da verificare. Limitare l'eventuale consiglio a un descrittore indipendente, ripiegare con NORMAL o alla chiusura e misurare i byte anticipati inutilmente.

A 96 MiB con riuso tardivo D riduce la durata netta di 123,411 e 80,861 ms e i tick occupati di 17 e 11. La CPU del processo varia di −22,566 e +7,893 ms. Il secondo confronto manca il criterio fissato. Le operazioni alle frontiere pesano fra 161,397 e 218,908 ms per finestra, talvolta meno proprio con D. Perciò confrontare anche la durata netta. L'intervallo fra inizio della prima fase e chiusura dell'ultima include le sonde intermedie, la banda è pari a 208 MiB diviso questo intervallo. Il p95 con sonde usa il 198° dei 208 intervalli ordinati. Gli intervalli per MiB misurano il completamento locale dopo il controllo, senza un client di rete.

Il tempo di processo viene da CLOCK_PROCESS_CPUTIME_ID. I tick globali ai bordi includono il lavoro del guest e delle sonde, con somma user, nice, system, irq, softirq e steal. Non sommare a parte CPU del processo, guest, irq o softirq. I campioni irq e softirq restano a zero con CONFIG_IRQ_TIME_ACCOUNTING disabilitato. Non dimostrano assenza di interruzioni. Le letture di memoria sono campioni ai bordi, non un massimo continuo. Dopo il rilascio esplicito, zero pagine residenti dei tre file e Cached globale 400 o 456 KiB. Il rilascio non misura la velocità di recupero spontaneo.

### Che cosa costa la sincronizzazione?

Dopo le letture, quattro sovrascritture per avvio da 8 MiB sullo stesso file già allocato. Dati distinti a ogni generazione. A usa fdatasync a ogni MiB, B lo esegue alla fine. Nei 16 casi si scrivono 8 MiB a sdb. Dopo ogni sincronizzazione finale i campioni indicano Dirty e Writeback a zero. La verifica espelle il file pulito, rilegge 8 MiB da sdb e confronta ogni byte. Dopo smontaggio si controllano il filesystem e tutti e tre i file con digest ricostruito indipendentemente sul PC.

| Semantica | Flush sdb per 8 MiB | Durata mediana ms | Ultimo tratto da fine write a chiusura, ms |
|---|---:|---:|---:|
| A, otto sincronizzazioni | 8 | 143,104 | 3,949–4,536 |
| B, una sincronizzazione | 1 | 121,883 | 22,016–38,051 |

Il minor tempo complessivo di B si accompagna a un'attesa finale maggiore. Conservare i punti di sincronizzazione richiesti. Il tempo prima della barriera finale non certifica la consegna persistente. Nessuna prova di crash o mancanza di alimentazione.

### Replay e provenienza

[storage.py](storage.py) rigenera il report da storage.json. I tempi delle fasi sono in ns, le pagine da 4 KiB, i settori da 512 B e gli indici delle finestre partono da zero. Le console private contengono l'intero meminfo e la riga completa di sdb ai bordi, la prima riga aggregata di stat e le unità fissate dal [programma](storage.c). L'estratto conserva i dieci campi indicati in memory_KiB, le due righe di contatori e gli istanti di ogni MiB. La macchina di base in plan.json elenca la RAM SIM-07 originaria, sostituita all'avvio come indicato da start.json e verificata contro MemTotal. L'avviso iniziale sul tentativo di riconoscimento ext2 precede il mount ext4, come nella fixture SIM-07.

Dalla directory tools/kirkwood-sim, senza avvii o accessi al banco, con STORAGE pari alla directory privata mem-04/storage

```sh
python3 -B -m unittest mem04.test_storage
python3 -B - "$STORAGE" <<'PY'
import json, sys
from pathlib import Path
from mem04 import storage
work = Path(sys.argv[1])
data = json.loads((work / 'storage.json').read_bytes())
assert storage.extract(work) == data
print(json.dumps(storage.report(data), sort_keys=True))
PY
```

Per una nuova replica separata, LAB è la radice locale out degli [ingressi QK-01](../qk01/inputs.json). NEW indica una directory nuova esterna a Git, senza virgole, con almeno 1 GiB disponibile. Usare l'interprete con pexpect. [acquire.py](storage/acquire.py) verifica gli ingressi, compila l'init statico, prepara la root e due dischi e controlla i file finali. [contrast.py](storage/contrast.py) genera una seconda sorgente privata scambiando le due fasi e ripete la matrice sui propri dischi. La chiusura dei due guest iniziali precede il secondo piano. Le impronte dei piani coprono rispettivamente il testo precedente le sezioni Risultati iniziali e Confronto finale. La verifica di un avvio fallito resta nel suo deposito. Non riutilizzare i dischi o i percorsi originali.

```sh
PYTHONPATH=. "$LAB/smb-191-server/env/bin/python" -B mem04/storage/acquire.py "$LAB" "$NEW"
PYTHONPATH=. "$LAB/smb-191-server/env/bin/python" -B mem04/storage/contrast.py "$LAB" "$NEW"
```
