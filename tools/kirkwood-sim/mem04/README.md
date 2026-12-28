# MEM-04 · Quando vale la pena spendere RAM sul NAS?

**Ricerca offline del 28 dicembre 2026.** Il budget del socket può eliminare rientri del produttore. Sul Samba cifrato di QEMU il guadagno a dose intera resta sotto il criterio. Le letture sequenziali e il riuso dimostrano lavoro evitabile con un costo di memoria diverso per servizio. Riferimento operativo invariato. [Decisione](../../../wiki/docs/testing/mem04.md) · [Mappa TCP](../../../wiki/docs/testing/mem04-tcp.md) · [Precedenti upstream](../../../wiki/docs/testing/mem04-fonti.md).

[Metodo 1.1 di main](https://github.com/LoreXaI/Revival-OS/blob/6e617046795c67d2855106d51abc57a8c45a60d4/wiki/docs/testing/metodo-laboratorio.md), verificato rispetto al remoto. Base del simulatore 8dccbd9, piano e primo modello 6bd68ed. Il mandato e gli addenda in conversazione danno priorità all'eliminazione del lavoro a parità di funzionalità e di protezioni. Il laboratorio non scrive nella candidata e non richiede alcuna modifica dei client né accesso fisico.

## Da dove partire?

| Domanda | Piano, risultati e limiti |
| --- | --- |
| Quali limiti condizionano le prestazioni assolute? | [Servizi e CPU per MiB](PROTOCOLS.md), [memoria osservata e attribuzione](MEMORY.md) |
| Che cosa resta del riciclo RX? | [MEM-01, durate, lotti e sincronizzazioni](LEGACY.md) |
| Si possono evitare letture e operazioni? | [Cache, riuso, scrittura e rientro](STORAGE.md) |
| Quanto costa consegnare al socket? | [Piano e guardie](PLAN.md), [addendum](ADDENDUM.md), [risultati TCP](TRANSPORT.md), [valori storici](RUNTIME.md) |
| Che cosa decide il primo arresto? | [Sorgenti e formule](SOCKET.md), [layout ARM](LAYOUT.md), [sonda del kernel](KERNEL.md), [mappa](MAP.md), [credito in volo](FLIGHT.md) |
| L'effetto arriva al servizio cifrato? | [Samba con e senza sonda](smb_results.md) |
| Come reagiscono le code e il servizio concorrente? | [Profili riservati](PROFILES.md), [modelli](MODELS.md), [altra attività nel ciclo](LOOP.md) |

## Riprodurre il risultato chiuso

Python 3.11 o successivo, sola libreria standard, checkout Git con l'oggetto 29214f170259a58575da8ffac3a038b355db3cd1 disponibile. Eseguire da tools/kirkwood-sim. Il controllo pubblico verifica il manifesto, legge i 141 file MEM-01 dall'oggetto Git, rigenera i modelli e le riduzioni dagli [estratti](../../../wiki/docs/testing/evidence/mem04/v1/manifest.json) e confronta il rapporto. I totali privati M1 e HYBRID sono testimoni di archivio, per ricalcolare tutte le righe servono i 64 file originali. I test su ingressi privati opzionali li usano solo se presenti. Nessun avvio o connessione nei replay.

```sh
python3 -B -m mem04 --verify
python3 -B -m unittest discover -s mem04 -t .
python3 -B -m unittest mem04.kernel_test mem04.smb_tests
python3 -B -m mem04 > "$DEST/report.json"
```

Per l'audit completo, indicare in ARCHIVE la radice privata dei risultati. Controlla anche gli oggetti ARM e ricostruisce gli estratti privati in memoria. Usare un albero originale, con le directory documentate nelle singole appendici.

```sh
PYTHONPATH=qk01 python3 -B -m mem04 --archive "$ARCHIVE"
```

La sequenza completa di 600 trasferimenti ARM926 su TCP ordinario è ripartita fra transport.json (36 + 36 + 20), extra.json (148 + 52 + 36), budget.json (103 + 55 + 22), admission.json (71) e flight.json (21). Il campo pause_ms veicola l'indice dell'esperimento nell'ABI di QK, le pause effettive sono quelle dei piani. Il formato aggrega mappe di frequenza, estremi di segmenti e intervalli relativi. I file grezzi privati conservano ciò che è stato raccolto, inclusi esiti negativi. Il ponte originario non salva PCAP integrali. Le serie MAP e FLIGHT conservano gli estremi di tutti i dati e i tempi relativi nel JSON privato. Ulteriori 29 controlli usano il kernel diagnostico, 21 esposizioni valide usano Samba e quattro avvii separati misurano ext4. Non sommare i diversi tipi di esposizione o riusare i risultati per calibrare le validazioni consumate.

## Se occorre una nuova simulazione

Il replay basta a verificare la campagna. Una nuova esecuzione genera altri tempi e non modifica il rapporto chiuso. Usare solo il laboratorio QK con zImage 6.12.119, Kconfig, QEMU, DTB e compilatore ARM verificati. LAB è la radice degli ingressi QK e CC il percorso assoluto del compilatore ARM. Per ciascuna coppia di guest scegliere una destinazione nuova esterna a Git sotto un deposito privato. La destinazione non deve esistere. I guest comunicano per socketpair, senza bind su reti esterne. Dati di prova sintetici e dischi temporanei. Gli override sono locali al singolo interprete. Eseguire in serie.

```sh
umask 077
export PYTHONPATH=qk01
for module in transfer lowat nonblock boundary producer reuse budget step loop admission flight
do
    name=$module
    if [ "$name" = transfer ]; then name=transport; fi
    python3 -B - "$module" "$LAB" "$DEST/$name" <<'PY' || exit 1
import sys
from pathlib import Path
from importlib import import_module
import_module("mem04."+sys.argv[1]).acquire(*(Path(x).resolve() for x in sys.argv[2:]))
PY
done
```

Per gli altri ingressi seguire separatamente [storage](STORAGE.md), [kernel](KERNEL.md), [layout](LAYOUT.md) e [G11](smb_results.md). I programmi di acquisizione SMB sono vincolati per digest. Eventuali modifiche richiedono un esperimento distinto. Le sorgenti storiche e le precedenti matrici restano immutate.
