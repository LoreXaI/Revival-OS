# SIM-07 · Consegna a richiesta singola in ARM926

Due avvii di Linux 6.12.119-arm926-md-lab su VersatilePB con una CPU ARM926, 256 MiB e TCP su loopback. Il primo isola la condivisione del core. Il secondo varia la distribuzione delle attese. Servono per verificare la semantica delle misure e confrontare previsioni con due osservazioni indipendenti dal codice del modello. Ogni avvio è una sessione indivisibile, con due finestre per braccio nello stesso sistema. Nessun fit su queste sessioni.

## Riprodurre il calcolo dai dati pubblici

Da questa directory, con Python 3.11 o successivo, passare al riduttore ciascun JSON pubblico. Il riduttore riapre i quattro ingressi incorporati, controlla le impronte e ricostruisce tutte le richieste. Il confronto con le righe pubblicate è esatto. I test sintetici usano lo stesso parser e coprono ordine, soglie inclusive, drenaggio e chiusure incomplete.

```sh
python3 -B reduce_guest.py "$EVIDENCE/sim07-arm926-b01.json"
python3 -B reduce_guest.py "$EVIDENCE/sim07-arm926-b02.json"
python3 -B -m unittest -v test_guest
```

Per l'autenticità del pacchetto controllare anche le impronte esterne del dossier e il collegamento al riferimento congelato. L'opzione di avvio registra il digest comunicato dal coordinatore. Chi conduce la prova riceve soltanto il digest.

## Che cosa misura ogni riga

In ogni avvio si procede nell'ordine A, B, B, A. Ogni finestra apre un nuovo socket, 16 richieste da un byte con una sola in volo e 16 risposte da 65.536 byte. Il client verifica tutti i byte, diversi per posizione. Il server impiega almeno 80 ms del proprio tempo CPU per risposta. Il calcolo include le letture di `CLOCK_PROCESS_CPUTIME_ID`. Il tempo sistema risultante dipende anche da queste letture. I due programmi hanno politica ordinaria e priorità uguale. L'ammissione richiede tutte le risposte corrette, fine dei processi, chiusura del guest e ingressi invariati.

- In `b01` A lavora da solo. B aggiunge un processo sempre eseguibile, sbloccato dopo il primo timestamp client. Un avanzamento richiede almeno 20 ms CPU. La riduzione conta gli avanzamenti completati entro ciascuna consegna e separa quelli successivi all'ultima. Una pausa è un intervallo di almeno 130 ms.
- In `b02` manca il concorrente. Dopo il calcolo, prima di riempire il buffer, A attende 80 ms a ogni richiesta. B attende 320 ms alle richieste 4, 8, 12 e 16. Le scadenze sono assolute a partire da `produced` e la soglia è 300 ms inclusi. Il campo `wait_ns` misura da `produced` a `wake`, anche dove si leggono solo i due orologi. HZ=100 e assenza di timer ad alta risoluzione rendono rilevante la differenza tra scadenza e risveglio. A parità di durata richiesta controllare anche la banda effettiva.

L'orologio comune è `CLOCK_MONOTONIC` del guest. La prima distanza parte dal timestamp precedente alla prima richiesta. Le altre partono dalla consegna precedente. Il controllo dei byte precedenti rientra nella distanza successiva. La distanza termina alla ricezione completa, prima del controllo dei byte correnti. Una pausa somma l'intera distanza. Le posizioni in `requests` partono da 1, gli indici nella console da 0. Le colonne `user_us` e `system_us` provengono da `getrusage` e sono campionate in sequenza dopo l'orologio CPU. Le letture di tempo di ciascuna riga sono vicine ma distinte.

`cpu_wall_ns` copre da `begin` a `produced` sul server. Contiene il calcolo e le attese durante il calcolo. `server` copre dal primo `begin` all'ultimo `sent`. Il client può avere già ricevuto la risposta quando il server riprende dopo la scrittura. Il valore TCP Linux è `tcpi_total_retrans` del server subito dopo l'ultima scrittura. Non copre la chiusura. I tempi di processo si sovrappongono all'intervallo cliente. Non sommarli al tempo di parete.

## Preparare un altro avvio

La ricetta riprende i pin, la generazione del seme DTB e le opzioni del [guest QK-01](../../qk01/guest/README.md). Occorrono Linux, e2fsprogs, Python con pexpect, la struttura di [inputs.json](../../qk01/inputs.json) per QEMU, DTB, dtc, kernel e Kconfig, e la toolchain Bootlin ARM con GCC 13.3.0 indicata in `arm926.py`. La root sintetica è di 8 MiB, ext4 senza journal, in sola lettura con snapshot. Contiene il solo init statico. Il kernel non supporta initrd. Non si carica una p1. Il guest usa `-nic none` e non apre porte host.

Scegliere una destinazione nuova per avvio con identificativo proprio. Da questa directory, per il profilo CPU, usare i comandi seguenti. Per il profilo delle attese aggiungere `--wait-profile` al solo comando `prepare`. Il sorgente esatto di b01 è nel commit `4a171d0`. La versione successiva supporta entrambi i profili. Il seme DTB, le impronte del disco generato e i tempi possono cambiare.

```sh
python3 -B arm926.py prepare --lab "$LAB" --out "$OUT"
```

Prima di un nuovo confronto, registrare il piano e congelare ipotesi e criteri con un'identità distinta. Usare il digest stampato da prepare e quello del nuovo confronto. Una seconda esecuzione nella stessa directory è rifiutata anche dopo un errore del guest.

```sh
python3 -B arm926.py run --lab "$LAB" --out "$OUT" \
  --plan-sha256 "$PLAN" --freeze-sha256 "$FREEZE"
python3 -B reduce_guest.py "$OUT"
python3 -B reduce_guest.py --pack "$OUT" > "$PUBLIC_JSON"
```

Verificare il contenuto della console prima di pubblicare altri JSON. La console conserva anche l'avviso del tentativo di mount ext2 con opzioni incompatibili, precedente all'esecuzione di init su ext4. Il confronto non qualifica i dischi o il montaggio. Il codice non riproduce SMB, i percorsi MD, il MAC Marvell, il costo delle primitive sulla scheda o una frequenza di pause trasferibile ai servizi del NAS.
