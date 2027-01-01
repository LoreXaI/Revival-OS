# La rivalutazione sequenziale serve sugli HDD?

Per la coppia rotazionale di H3 si conserva il selettore originale. La
[patch autonoma](hdd-next.patch) abilita su md0 una soglia in KiB per il
solo ramo HDD, spenta per default. Non modifica il significato di Nonrot,
il ramo SSD, la precedenza del recupero, rdev_readable, i percorsi
badblock o LDMIA-U. Non ha tutte le esclusioni aggiuntive RR-LBA. Si
limita a richiamare la scelta del kernel sui membri già ammissibili. Da
qualificare anche la conseguenza di visitare due membri invece di uscire
subito, incluso il flag R1BIO_FailFast. Nessuna distribuzione al banco.

## Riproduzione

Usare sorgenti e obj privati di target già ricostruiti per RX2R come
descritto nel ramo experimental/diag-v3-rx, stesso RAID1 H3. Verificare
il digest del sorgente nel generatore. Dalla radice del simulatore, con
ambiente Bootlin di hr-softirq-01/a/env, directory di output nuove
assolute, file di confronto esterno e TMPDIR eseguibile, eseguire

```bash
bash diagv3/hdd/next/module.sh "$WORK/target" "$OUT/a"
bash diagv3/hdd/next/module.sh "$WORK/target" "$OUT/b"
for kind in native next rr; do
    cmp "$OUT/a/$kind/raid1.ko" "$OUT/b/$kind/raid1.ko"
done
python3 -B -m diagv3.hdd.next.replay "$OUT/a" > "$OUT/result.json"
cmp "$OUT/result.json" ../../wiki/docs/testing/evidence/diag-v3-storage/next-v1/next.json
```

Le build esterne di controllo normalizzano i percorsi incorporati con
-fmacro-prefix-map. Il primo confronto senza normalizzazione divergeva
per il nome del sorgente. Verificare l'esportazione aggiuntiva
param_ops_uint anche nel Module.symvers di H3. Il modulo non entra nei
kit. MD_RAID1=m e MODULE_UNLOAD disabilitato impongono selezione prima del
caricamento e riavvio controllato per ripristinare il modulo originale.
La soglia 0 ripristina la politica per le nuove decisioni, senza
annullare richieste né azzerare la storia. Prima di ogni prova reale
servirebbero confronto con sorgenti H3 puliti e catalogo, modulo corretto
nel primo caricatore, verifica dei riferimenti di ritorno e prove di
avvio, guasto, recupero e riavvio. Mai sostituire a caldo.

## Discriminante

Il replay compila su host le funzioni reali di aggiornamento sequenziale e
scelta su due membri leggibili. La prima divergenza sui due ordini di
events.json usa lo snapshot dopo la scelta e si ferma al primo disaccordo.
Non si possono riusare i successivi nr_pending una volta cambiato membro.
Il test esclude un candidato IO_BLOCKED, controlla il modo zero, un valore
invalido, il ramo degradato e il comportamento Nonrot con e senza io_opt.
Non emula gli errori MD. Il confronto RR usa il bit del primo settore
dopo aver assunto entrambi i membri idonei.

La seconda prova riprende la barriera tra concessioni di fronts/order_model.
Profilo sintetico di 264 MiB utili da 1 GiB, senza spreco, anticipi distinti,
due FIFO indipendenti, prima posizione libera, 50 µs per BIO, disco 0 a
80 MiB/s e secondo a 80 o 40. Costo per salto di 0, 2 o 10 ms. GROW512
usa 128 KiB fino a 4160 pagine e poi 512 KiB. La soglia del modulo opera
anche prima della crescita. L'interlacciato usa l'ordine 0,2,1,3 sulle
quattro parti quando suddivisibili, senza dividere un BIO indivisibile.
Con BIO da 512 KiB l'interlacciato si riduce al nativo in quella finestra.
Le misure sono tempo di servizio modellato, intersezione dei soli intervalli
di trasferimento utile, cambi di membro, salti di posizione, KiB sul secondo
e p99 tra concessioni drenate. L'insieme dei settori coincide fra bracci
all'interno della riga. Nessuna stima di fusione, coda reale, cache HDD,
latenza NFS o guadagno CPU. La sovrapposizione fra finestre può cambiare
il verdetto. Una nuova misura discriminante dovrebbe provare anticipo
effettivamente simultaneo oltre al solo numero di richieste.

## Sensibilità alla posizione

La prima finestra estesa parte 32 pagine dopo il marcatore.
Per la partenza a 4128, 4192 o 6528 pagine usiamo rispettivamente
16640, 16896 o 26240 KiB. Manteniamo il passo fino a fine dose come
ipotesi favorevole. Le concessioni vere possono cessare prima.
Il replay sottrae solo le intersezioni fra trasferimenti di dati dei due
membri. Registra separatamente la parte dei riposizionamenti coperta
dal trasferimento dell'altro disco. Due seek sovrapposti non costituiscono
consegna utile. Il tempo senza trasferimento include anche i comandi.
Il test verifica per ogni caso la conservazione del tempo totale.
Per tre e quattro membri, esclusioni, flag di errore e mapping RAID10
vedere [geometrie](../layouts/README.md).

## Treno limitato dalle concessioni osservate

Da tools/kirkwood-sim, eseguire anche il confronto che usa la sola
sequenza di concessioni del guest lungo. Il modello impone i confini
a tutte le politiche, senza dedurre i BIO da una READ. Lo spostamento
di 64 KiB richiede un ultimo tratto più corto. Il limite di 512 KiB per
BIO permette una sola richiesta per concessione. Le durate vere dei
salti, l'ordine delle emissioni e i completamenti fisici restano ignoti.

```bash
P=../../wiki/docs/testing/evidence/diag-v3-storage/next-v1
python3 -B -m diagv3.hdd.next.bounded "$OUT/a" "$P/markers.json" | cmp - "$P/bounded.json"
```
