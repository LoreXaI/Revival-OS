# Diagnostica del veto storage in standby

SD1 è un lettore di laboratorio derivato dal [profilo standby](../standby/README.md).
La preparazione crea una nuova directory. Lascia intatti il lettore usato su H3,
il firmware, il canale IRQ e le prove precedenti. Il generatore verifica prima
la base e poi [le quattro impronte finali](profile.sha256).

## Che cosa misura

Il lettore conserva l'ordine e la valutazione a corto circuito dei controlli.
Al primo predicato storage falso registra il codice e il tempo in nanosecondi
di `CLOCK_MONOTONIC` sul NAS. Se fallisce anche una verifica successiva,
conserva l'ultima come motivo secondario. Non forza l'esecuzione dei controlli
saltati. Un errore di un helper che restituisce solo un valore assente rimane
distinguibile al livello del predicato chiamante. Il codice non identifica
automaticamente la syscall o il processo responsabile.

La [patch](storage.patch) collega le etichette ai predicati. La
[tabella nel decodificatore](decode.py) distingue 102 codici fra controlli
sull'attestazione della politica, campi di gate, RAID, ext4, dischi, cache
diagnostiche, stabilità dei file, marcatori e continuità fra campioni.
Il numero di codici include rami difensivi e non rappresenta una copertura
sperimentale di tutti i possibili guasti.

Solo una risposta negativa storage riceve il suffisso seguente prima di LF.

```text
 sd1=primo:indice,ultimo:indice,monotonic_ns,generazione_iniziale,generazione_finale,pubblicazione_s,marcatori
```

- L'indice 0 indica un predicato senza indice. Per i dischi è 1 o 2, per
  `GATE_BIT` il campo 3–7 e per i marcatori la verifica 1 o 2. `NONE:0`
  indica l'assenza del secondo motivo.
- Il lettore estrae solo il suffisso numerico canonico `evaluated_generation`
  dagli ultimi 64 byte al massimo di `status.json` in RAM. La prima lettura
  precede i controlli, la seconda avviene solo dopo un veto. Il valore
  appartiene allo stato pubblicato. Il firmware pubblica separatamente
  [status, gate e history](https://github.com/LoreXaI/Revival-OS/blob/5344b79185b401789551d58f9d736167f8036b97/buildroot/full-system/storage-protection/storage-protection.c#L1182-L1191).
  Un cambio di generazione da solo non provoca alcun veto e non prova che
  il lettore abbia visto una particolare versione di gate.
- La pubblicazione è l'uptime in secondi già validato di `protection-input`.
  Tempo monotono, generazioni e pubblicazione con valore 0 diventano
  `null`. Non si sottraggono direttamente tempi di macchine o clock diversi.
- Le sei posizioni registrano tre coppie pending/overflow, all'ingresso,
  alla verifica finale e dopo la decisione. `0` significa assente, `1`
  presente, `?` illeggibile e `-` controllo saltato. L'ultima coppia è
  solo descrittiva. I campi sono osservati in sequenza, senza lock aggiuntivi.
- Il canale resta limitato a 256 byte incluso LF. Le risposte di successo
  sono invariate. `diagnostic_decoder(original)` avvolge il decodificatore
  standby, verifica il prefisso originale inclusa l'ancora, conserva i byte
  privati e impone il rifiuto anche per estensioni malformate. Il supervisore
  continua ad arrestarsi alla prima risposta negativa. I dati pubblici di
  prova omettono le identità e i timestamp assoluti.

## Riproduzione

Eseguire da questa directory con Python 3 e la toolchain Nettle del profilo
standby. Impostare POLICY al percorso dello script originale
`buildroot/full-system/storage-protection/storage-protection.sh`. Le opzioni
di libreria e degli header dipendono dalla toolchain. Il percorso di lavoro
deve trovarsi su un filesystem che consente l'esecuzione.

```sh
set -eu
work=$(mktemp -d)
sh ../standby/prepare.sh "$POLICY" "$work/base"
sh prepare.sh "$POLICY" "$work/new"
sh "$work/base/protocol/build.sh" fixture "$work/original"
sh "$work/new/protocol/build.sh" fixture "$work/plain"
CPPFLAGS="${CPPFLAGS:-} -DSTORAGE_BARRIER" sh "$work/new/protocol/build.sh" fixture "$work/fixture"
sh "$work/new/protocol/build.sh" device "$work/device"
python3 -B regression.py "$work/new" "$work/fixture"
python3 -B "$work/new/health/check_irq.py" "$work/fixture"
python3 -B check_overlap.py "$work/new" "$work/fixture"
python3 -B check_cost.py "$work/new" "$work/original" "$work/plain"
```

Per le prove ARM aggiungere `qemu-arm -cpu arm926 -L "$P1"` prima
dell'eseguibile fixture nei primi tre comandi Python e dopo entrambi
i binari in check_cost.py. Non eseguire il binario device in questi test.
Le pipe di sincronizzazione richiedono sia HEALTH_FIXTURE sia STORAGE_BARRIER.
La prova ferma il lettore fra lettura e verifica dell'inode, effettua
una sostituzione atomica in un albero sintetico e sblocca il lettore.
Il caso periodico esegue sette campioni sani prima del cambio all'ottavo.
La successione è imposta, senza assumere la frequenza della coincidenza su H3.

La regressione controlla i motivi SD1 e poi confronta la risposta storica
senza estensione. Due sostituzioni di orari attesi sono limitate ai campi
temporali per evitare di alterare per caso le stesse cifre nel digest.
Il confronto dei costi usa due fixture senza barriere, otto coppie alternate
e 128 risposte per processo. Include l'avvio e, in emulazione, il lavoro
di QEMU. Le durate dipendono dall'host. Il confronto verifica anche
l'identità di tutte le risposte sane.

## Prima di un impiego fisico

Vincolare esplicitamente le nuove impronte del lettore e dell'adattatore
alla stessa immagine e alle ricevute del supervisore. Riprovare la catena
completa, inclusi rifiuti, budget temporali e rientro, prima del carico.
Mantenere le scadenze, la frequenza e lo stop al primo errore. Un eventuale
lotto indipendente deve rispettare il protocollo congelato. Nessuna
abilitazione del banco deriva dalla generazione di questi file.
