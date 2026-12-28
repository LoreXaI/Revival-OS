# Quanto dura il confronto di due copie RAID1?

**RAID1-OPT-01 · DIAG-REF · RC01/1 · Linux 6.12.119.** È una variante autonoma di `raid1.ko` per il laboratorio. Cronometra il ciclo sulle pagine del **riferimento**. Le composizioni REF, C4, LDMIA e BITMAP rimangono prive del raccoglitore. Il costo sul NAS resta da misurare.

[PHY-01 DIAG](https://github.com/LoreXaI/Revival-OS/blob/01728f3/kernel/phy01/s5.md) spiega perché i tempi fra richiesta, completamento e permanenza del worker sul core non identificano la durata del confronto. Qui il primo orologio segue la costruzione delle lunghezze e il secondo precede la contabilità delle differenze. L'intervallo include indirizzamento, controllo del ciclo ed eventuali IRQ o deschedulazioni. Si conservano l'ordine originale, il primo disaccordo e tutti i rami di uscita. Nessun lock della sonda è trattenuto durante il confronto. Nessuna scrittura su MD.

## Come riprodurre la verifica senza installare nulla?

Usare da questa directory gli ingressi fidati dello [stesso costruttore](../build.py) e due destinazioni assolute nuove. Per un albero Kbuild guest dedicato copiare anche `rc01.h` in `drivers/md/` prima di applicare `DIAG-REF.patch` con `patch -p1 --fuzz=0`.

```sh
python3 -B build_diag.py "$OBJ96" "$SRC96" "$DEST1"
python3 -B build_diag.py "$OBJ96" "$SRC96" "$DEST2"
cmp "$DEST1/diag.json" "$DEST2/diag.json"
cmp "$DEST1/raid1.ko" "$DEST2/raid1.ko"
python3 -B -m unittest -v test_diag
```

H3/96 `e6f1dd08`, source `raid1.c` `2b3105f8`. Due build in cartelle diverse producono lo stesso risultato. Il controllo
`modpost` ricrea `raid1.mod.c` identico prima di riusare `raid1.mod.o`. I 13 nuovi simboli provengono tutti da `vmlinux`. Rimane la dipendenza da `md-mod`. Modulo dopo strip di 43.684 B, 3.560 B in più sul filesystem rispetto a REF. Con `size` si passa da 26.801/586/0 a 28.767/642/16.464 B per testo, dati e BSS, senza contare allineamenti, pagine e strutture del kernel.

| Verifica | Impronta o posizione |
| --- | --- |
| SHA-256 modulo | `3e6d3c09aedc7dc62b41f19b967aad30849d4ef03b51ff196f9d075bf2fdc661` |
| Build ID modulo | `2da3b06519b4a348702fa388cb722a71a43d6741` |
| Rilocazioni ARM | `ktime_get` a 0x5d98, cronometro vuoto a 0x5db8, `memcmp` a 0x5e9c, orologio finale a 0x5ec4, chiamata locale a `rc01_push` a 0x5f0c |

La [fixture sintetica](fixture.c) esercita il vero corpo di `rc01.h` con primitive kernel sostituite. Copre esclusiva, errori di comando, arresto, apertura successiva, scadenza, abbandono, evento di una generazione precedente, disaccordo, errore di lettura, cambio del worker, uscita da check e saturazione. Il decoder rifiuta 22 casi malformati. La fixture non esercita i lock reali, il filesystem proc, l'I/O o un worker Linux. Per verificare anche la geometria a 32 bit usare la cartella di build già creata.

```sh
grep -v '^#include' rc01.h > "$DEST1/observer.inc"
cc -I"$DEST1" -fsanitize=undefined,address -g -O1 fixture.c -o "$DEST1/host"
"$DEST1/host" > "$DEST1/host.bin"
"$CC96" -I"$DEST1" -static -marm -march=armv5te -O2 fixture.c -o "$DEST1/arm"
"$QEMU_ARM" -cpu arm926 "$DEST1/arm" > "$DEST1/arm.bin"
cmp "$DEST1/host.bin" "$DEST1/arm.bin"
python3 -B decode.py "$DEST1/arm.bin"
```

Entrambi producono i medesimi **192 B sintetici**, SHA-256 `568d2ea12cba00465f46116b96f0ffe8963d2966220b719f68cf7961a0a4392a`. I tempi in questi due file sono costanti della fixture.

## Contratto RC01/1

Solo `md0` 9:0, RAID1 con due membri sani, check esplicito, pagine 4 KiB. Il custode esterno deve attestare identità, stato di entrambi i membri, assenza di sostituzioni o altre attività e continuità del medesimo check a tutti i bordi. L'osservatore non avvia, cancella o autorizza la manutenzione. Il ramo non raggiunto in caso di nessuna lettura primaria riuscita non può essere osservato qui. Qualunque errore dell'array invalida la finestra, anche se il flusso RC01 appare completo.

- Inizialmente spento. Un solo descrittore `O_RDWR|O_CLOEXEC` su `/proc/raid1_cmp`, modo 0600, `CAP_SYS_ADMIN`. Se il nodo manca, la prova è esclusa e la personalità continua a registrarsi. Mai sostituire a caldo.
- Sul medesimo descrittore scrivere un byte ASCII `1` per il confronto oppure `2` per due letture consecutive del clock immediatamente prima del confronto. Il lavoro RAID procede in entrambi i casi. Una sola attivazione per apertura. Nessun carattere di fine riga.
- Scrivere `0` per fermare, poi leggere fino a EOF sullo stesso descrittore, in RAM. La lettura durante l'acquisizione restituisce EBUSY. Ultima chiusura del descrittore, inclusa la morte dell'unico titolare, ferma e azzera il deposito. Conservare il flusso originale con impronta e identificativi del modulo e dell'avvio prima di ridurre con `python3 -B decode.py acquisizione.bin`.
- Limite di tempo 12 s. Oltre la scadenza il worker rifiuta nuovi campioni, con lavoro differito di arresto anche in assenza di confronti. Nessun riuso della generazione. Limite fisso di 256 gruppi, 16.448 B con intestazione. Solo il primo record eccedente è contato e arresta la sessione. Nessuna scrittura circolare. La sessione successiva non eredita dati della precedente.

Formato binario little endian distinto da PY01 e SIM-08. Nessun nuovo codice evento nei gruppi S5/S7. L'intestazione di 64 B `<8I4Q` contiene magic RC01, versione 1, generazione, modalità 1 o 2, PID del worker, motivo, numero di gruppi, perdita, tempi monotoni in ns di avvio, scadenza, fine e nascita del worker. Motivi **1** stop esplicito, **2** scadenza, **3** lettura fallita, **4** disaccordo, **5** contesto invalido, **6** capacità superata. Una causa diversa da 1 o l'assenza di gruppi esclude la misura. Un confronto ancora in corso allo stop resta fuori.

Ogni gruppo di 64 B `<5Q6I` descrive al massimo 64 confronti di blocco terminati e uguali. Primo inizio, ultima fine, somma, minimo e massimo delle durate in ns, poi numero di blocchi, byte logici, invocazioni di confronto delle pagine, pagine parziali, blocchi con differenza nei contatori di cambio di contesto e blocchi di almeno 1 ms. Il residuo finale conserva la numerosità vera. I volumi sono ricavati a posteriori dai settori dei soli blocchi uguali, fino a 64 KiB. Una divergenza o un errore fermano la misura prima di accreditare qualsiasi byte di quel blocco. La soglia di 1 ms dà una classe di durata, non una distribuzione completa delle pagine.

## Come stimare la perturbazione?

A 35,976 MiB/s con blocchi interi si attendono circa 576 blocchi/s, 1.151 letture di clock/s e 576 B/s di gruppi aggregati, più intestazione e arrotondamento del residuo. Con 1 µs aggiuntivo per blocco il costo sarebbe 0,058 punti di core. È un budget condizionale.

Confrontare REF, DIAG-REF spento, parentesi vuota, OFF/ON/OFF sulla stessa dose, posizione e stato iniziale. Quantificare scarti, lavoro MD, CPU globale/MiB, avanzamento dei servizi e drenaggio. Il controllo vuoto stima parte del costo delle letture. Non sottrarlo meccanicamente se dispersione e perturbazione sono comparabili al vantaggio. Conservare esclusi i gruppi disturbati e le finestre incomplete. Verificare anche la CPU del worker su intervalli esterni. S7 in una composizione distinta può circoscrivere le interferenze sul medesimo avvio con PID, nascita e clock concordi. I singoli confronti non sono posizionabili nel gruppo. Anche in assenza di cambi di contesto restano possibili IRQ, softirq e perturbazioni della cache. La metrica prodotta è **tempo trascorso per MiB**, insufficiente da sola per attribuire una quota CPU o ricalibrare SIM-08.

Per il ritorno chiudere ogni descrittore, conservare gli esiti e verificare il ripristino a freddo della p1 di riferimento e la nota del modulo caricato con la procedura del ramo. Le misure interne rimangono separate dalle comparazioni primarie.
