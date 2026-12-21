# ETH-06 F2.1 · Verifica del kernel con DTB e immagine di recupero

La [ricostruzione delle immagini](../README.md) proietta un margine di 167.276 B. Qui il controllo ricompone in memoria intestazione e DTB, verifica il risultato e lo scarta. Due esecuzioni hanno prodotto lo stesso [estratto](result.json).

| Controllo in byte | H3 | ETH-T0 v4 |
| --- | ---: | ---: |
| Immagine con DTB di 11.692 B e intestazione di 64 B | 1.665.316 | 1.667.732 |
| Spazio residuo nel prefisso di 1.792 KiB | 169.692 | 167.276 |
| Spazio residuo nello slot da 2 MiB | 431.836 | 429.420 |
| Distanza tra fine residente e prima copia a 8 MiB | 2.997.648 | 2.885.680 |

[wrapper.py](wrapper.py) verifica le impronte del simulatore del formato di recupero, del controllo della mappa RAM e del lotto ARM precedente. Ripete il collegamento e la compressione. Richiede che il contenitore H3 coincida byte per byte con quello archiviato, compresa l'impronta del prefisso completato con zeri. Per entrambi controlla CRC, indirizzi, carico, dimensione e identità dei componenti. Respinge alterazione del corpo, troncamento, byte in coda, ingresso errato e DTB diverso anche con CRC ricalcolato.

Il controllo riprende la mappa di riferimento e la dimensione di lavoro del decompressore. L'immagine RootFS1 di 9 MiB viene verificata e decompressa sul PC fino a 16.185.344 B. Il controllo finale rilegge la coppia di ritorno. I due kernel espongono i medesimi 6.301 nomi previsti da Module.symvers. Sui 49 moduli di archivio si controllano impronte, stringa di release e risoluzione per nome dei 1.831 simboli forti esterni distinti, inclusi i fornitori fra moduli. Restano da verificare compatibilità binaria in esecuzione, dipendenze in ordine di caricamento e riserve di memoria reali.

## Riproduzione

Usare gli stessi ingressi privati e le stesse variabili assolute del [controllo precedente](../README.md), con readelf GNU. Servono anche Module.symvers, SHA256SUMS, i moduli e la coppia archiviata in H3DIR/pair. FIXTURE deve trovarsi nel checkout del simulatore, con gli strumenti di recupero corrispondenti. Eseguire in una cartella temporanea del laboratorio.

```sh
set -eu
umask 077
export LC_ALL=C PYTHONDONTWRITEBYTECODE=1
check="$FIXTURE/arm/image/wrapper"
(cd "$check" && sha256sum -c SHA256SUMS)
nice -n 12 python3 -B "$check/wrapper.py" > replay.json
cmp "$check/result.json" replay.json
```

La prova termina prima dell'avvio. Non distribuisce immagini, non scrive sul dispositivo e non misura il costo della sonda. Il passaggio sul banco richiede una procedura distinta per caricamento e rientro, poi confronti separati H3, sonda spenta e sonda attiva.
