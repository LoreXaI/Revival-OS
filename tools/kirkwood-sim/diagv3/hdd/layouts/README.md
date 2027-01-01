# Quali copie può scegliere MD?

Linux 6.12.119, sorgenti H3, modello host su dischi sintetici. La
[sonda HDD](../next/README.md) interviene solo sulla coppia rotazionale.
Con tre e quattro copie la protezione mantiene la scelta originale. Il
ramo nativo per dispositivi non rotazionali consente di studiare l'effetto
della rivalutazione su più copie senza estendere la patch agli HDD.

## Replay

Da `tools/kirkwood-sim`, con il risultato m3 della [ricetta di
compilazione](../next/module.sh) e i sorgenti del corrispondente target.

```bash
export TMPDIR=/tmp
nice -n 19 python3 -B -m diagv3.hdd.layouts.replay "$WORK/m3" "$WORK/target/src/drivers/md" --verify
nice -n 19 python3 -B -m unittest diagv3.hdd.layouts.test_layouts
```

Per ottenere il JSON su stdout omettere `--verify`. Il
[replay](replay.py) vincola i sorgenti alle impronte dell'[estratto](extract.json).
Riusa il metodo di estrazione di [next](../next/replay.py), lo stub e il
wrapper. La struttura di prova ha due slot per membro, il secondo gruppo
vuoto salvo una controprova con ciascuno slot di sostituzione occupato. Le funzioni C per sequenzialità, soglia, leggibilità, scelta
e aggiornamento delle letture vengono dal sorgente. I due profili reali
conservano la guardia. Solo nel terzo oggetto host, whatif_hdd128,
la stringa C in memoria ammette 2–4 copie e verifica tutti gli slot
da raid_disks incluso a 2 × raid_disks escluso. Su ciascuna geometria
ogni sostituto, introdotto singolarmente, inibisce la rivalutazione.
La controprova chiama solo il predicato con un puntatore sentinella. Primitive atomiche e bit sono simulati in serie. La BBL è una
risposta booleana impostata dal test. Nessuna modifica al kernel.

## Dodici richieste contigue da 128 KiB a partire da 1 GiB

Le cifre indicano il membro scelto per ogni BIO. Si emettono gruppi di
1, 4 o 12 richieste completate poi nell'ordine di invio. La soglia
sperimentale sugli HDD è 128 KiB. Per il confronto nativo Nonrot si
imposta io_opt a 128 KiB. La variante spenta riproduce il riferimento
HDD, il ramo Nonrot dà lo stesso esito prima e dopo la patch.

| Copie e politica | Gruppi da 1 | Gruppi da 4 | Gruppo da 12 |
|---|---|---|---|
| HDD nativo 2/3/4 o sonda HDD 3/4 | 000000000000 | 000000000000 | 000000000000 |
| Sonda HDD 2, modello HDD 2 o Nonrot 2 | 010101010101 | 011101110111 | 011111111111 |
| Modello HDD 3 o Nonrot 3 | 010101010101 | 012201220122 | 012222222222 |
| Modello HDD 4 o Nonrot 4 | 010101010101 | 012301230123 | 012333333333 |

Fra più alternative inattive a parità di carico prevale la prima
incontrata. Se tutti hanno richieste pendenti, prevale il membro
sequenziale. L'alternanza con drenaggio a ogni BIO lascia quindi inutilizzate
anche copie disponibili e non produce sovrapposizione. Le tracce del modello HDD esteso coincidono con Nonrot per queste
sequenze. Non si generalizza alle discontinuità con tutti i dischi occupati,
dove il kernel distingue posizione della testina e carico.

### Una scelta invariata può cambiare il trattamento degli errori

Su due HDD la sonda cambia il flag R1BIO_FailFast osservato all'uscita
di choose_best_rdev, da 100000000000 a 111111111111. read_balance azzera
il bit in ingresso. Il ciclo lo imposta al secondo membro leggibile
visitato. Il ritorno sequenziale anticipato sul primo può impedirlo.
Con alternative tutte occupate, anche la seconda richiesta sullo stesso
membro 0 cambia da [0,0,0,0] a [0,1,0,1] in all_others_busy. Il modello
esteso riproduce il cambio a tre e quattro copie, la patch reale resta
sul risultato nativo in quei due casi.

La tupla contiene membro, flag per BIO e due esiti del predicato di
raid1_read_request estratto dal C, variando il flag FailFast del membro
scelto da spento ad acceso. Solo con entrambi i flag attivi MD aggiunge
MD_FAILFAST, qui sentinella 1. In md.h:35 corrisponde a REQ_FAILFAST_DEV
e REQ_FAILFAST_TRANSPORT. Se la lettura fallisce, raid1_end_read_request
verifica di nuovo entrambi per chiedere il retry. Nella gestione
successiva in RW il flag del membro incide sulla scelta tra md_error
e fix_read_error. Percorsi sorgente in next/raid1.c, righe 378–405,
807–809, 885, 1439–1441 e 2702–2717. Prima di ogni trasferimento verificare
il flag effettivo dei membri e le conseguenze sul recupero in guest.
Nessuna deduzione sugli errori reali dal solo bit R1BIO_FailFast.

La chiave skip elenca gli esiti per maschera crescente di slot esclusi
sulla seconda richiesta, con la prima pendente sul membro 0. Un bit per
slot. Il trattino significa -1 del solo selettore primario. Le sei cause
controllate separatamente sono IO_BLOCKED, assenza, Faulty, WriteMostly,
recupero incompleto e intervallo segnalato. Si confrontano 28 maschere
per causa e sei profili, 1008 riscontri. Le esclusioni sono locali
alla scelta con stato globale invariato. Non esercitano gestione reale
del degrado, ricerca di una copia parziale o lenta, errore, retry,
manutenzione, concorrenza o ritorno in servizio. Il test non misura tempi,
CPU, parallelismo fisico o riposizionamenti e non autorizza promozioni.

## Stripe e contratto di volume

Per RAID10 n2 a quattro dischi la funzione C originale
`__raid10_find_phys` (raid10.c, 578–639) associa i chunk pari a 0 e 1,
i dispari a 2 e 3. Con chunk sintetici da 256 settori il replay verifica
anche l'ultimo settore dei primi sei chunk. La tupla riporta indice,
coppia e settore fisico iniziale relativo, prima di data_offset. Il
sorgente `read_balance` (720–848) itera sulle copie della regione e tiene
conto dei membri idonei, degli errori e del carico. Questo secondo
percorso è stato letto soltanto. Nessuna estensione a far o reshape.

Per RAID0 si considera solo l'anticipo sul volume. La posizione dipende
da zona e chunk in raid0.c, map_sector (322). Per RAID5/6 la stripe dati
usa il numero di membri meno max_degraded. `raid5_compute_sector`
(raid5.c, 2987) applica il layout di parità e `raid5_read_one_chunk`
(5455) considera la lettura del membro dati. La parità non offre un secondo
membro equivalente da scegliere per ogni lettura. Solo revisione sorgenti
per questi livelli.

Una futura politica può proporre per volume un tetto in pagine, budget
aggregato e permesso di cooperazione. L'apertura governa la crescita in
base alla domanda, MD delimita le copie utilizzabili per ogni intervallo.
Per un solo disco resta utile modulare la domanda. Con striping lasciare
a MD la mappatura. In presenza di copie, valutare separatamente il costo
dei salti e la continuità del secondo lettore. Nessun nuovo controllo
persistente o cambio del layout nel replay.
