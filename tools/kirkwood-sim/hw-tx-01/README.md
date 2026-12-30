# HW-TX-01 · Osservazione per ASYM-01

Solo ricerca offline. La patch è esclusa da kernel, firmware e serie di produzione. Non aggiunge accessi ai registri. La configurazione rilevata dal driver è specifica di ciascun controller.

## Come riprodurre i conti

Dalla radice di experimental/kirkwood-sim, senza rete, con Python 3 e la libreria standard.

```sh
T=tools/kirkwood-sim/hw-tx-01
E=wiki/docs/testing/evidence
(cd "$E/hw-tx-01/v1" && sha256sum -c SHA256SUMS.txt)
python3 -B "$T/test_hwtx.py"
python3 -B "$T/replay.py" "$E" | cmp - "$E/hw-tx-01/v1/result.json"
```

Per ripetere anche l'estrazione dai grezzi privati, usare la directory di caratterizzazione ETH-06 F6 94. Lo script verifica le otto distinte tramite la ricevuta pubblica, poi il digest di ogni cache91, il completamento della posizione e l'accoppiamento delle porte. Estrae solo frequenze, ruolo, posizione e impronta. Non riapre la validazione del turno 85.

```sh
python3 -B "$T/replay.py" "$E" --archive "$LAB/eth-06/b/f6-94-characterize" | cmp - "$E/hw-tx-01/v1/clocks.json"
```

Il secondo calcolo usa come termine di confronto la FIFO di opt02/tx. Con 200 MHz e il modello TCLK ordinario del manuale 6281 una ricarica ogni otto cicli equivale a un passo da 40 ns. A 900 Mbit/s si aggiungono 288 unità da 1/64 B per passo. Il caso discreto varia la fase iniziale da 0 a 39 ns, raggruppando tutti gli istanti equivalenti ai bordi interi in ns. Porta inizialmente piena, q0 ipotizzata non limitante, soglia stretta oltre 1.536 B, addebito a inizio trama. MSS 1.448 B, durata di linea sempre calcolata con altri 90 B. Nel secondo modello si escludono dall'addebito 8 B di preambolo e SFD, 12 B di intervallo e 4 B di FCS. Le ipotesi non identificano la convenzione usata dal 6282. Nessun modello di EJP, PTP, feedback TCP, pressione dell'anello o costo CPU.

## Verifica separata del solo oggetto

Usare una copia temporanea dei sorgenti e la configurazione ARM H3 della composizione 96, Linux 6.12.119, GCC Bootlin 13.3.0. Verificare driver, .config e oggetto di controllo rispetto al manifesto. Il sorgente H3 include il riarmo NAPI della candidata. Il file driver.c rappresenta una copia di drivers/net/ethernet/marvell/mv643xx_eth.c. Applicare solo alla copia diagnostica e confrontare il digest risultante. A parità di nome relativo, Kbuild e toolchain, ricompilare il singolo oggetto.

```sh
patch --dry-run --fuzz=0 "$COPY/drivers/net/ethernet/marvell/mv643xx_eth.c" < "$T/h3-96-hw-tx-profile.patch"
patch --fuzz=0 "$COPY/drivers/net/ethernet/marvell/mv643xx_eth.c" < "$T/h3-96-hw-tx-profile.patch"
make -C "$COPY" O="$OBJ" ARCH=arm CROSS_COMPILE="$CROSS_COMPILE" drivers/net/ethernet/marvell/mv643xx_eth.o
"${CROSS_COMPILE}objdump" -dr --disassemble=hw_tx_profile_show "$OBJ/drivers/net/ethernet/marvell/mv643xx_eth.o"
```

Il controllo originale riusa gli argomenti del compilatore in .mv643xx_eth.o.cmd, le intestazioni generate e il mapping del prefisso del sorgente, con destinazione esterna. Il ramo sysfs di Linux 6.12.119 riserva il primo gruppo all'eventuale driver. Verificare nuovamente che sia libero se cambia la base. Il disassemblato della funzione aggiunta accede ai campi in RAM e chiama netif_carrier_ok e sysfs_emit. Nessun firmware prodotto o avviato da questa prova.

## Osservazione futura

Solo B, quando un firmware diagnostico già previsto includerà l'attributo. Sul firmware corrente la mancanza del file significa dato indisponibile. Integrare una singola lettura per interfaccia già identificata nella normale raccolta passiva. Verificare che ramo, boot, interfaccia e dispositivo corrispondano alla distinta. Il campo port vale 0 per entrambi i controller, perciò usare anche il ruolo GE0 o GE1 determinato dal percorso del controller. Conservare intestazione, tempi, ruolo, MTU già censita e stato link. Non cambiare MTU, stato del link o driver per ottenere la misura.

```text
/sys/class/net/<interfaccia>/hw_tx_profile
hw-tx-v1 port=<int> carrier=<0|1> tx_bw_control=<0|1|2> t_clk_hz=<Hz> txq_count=<numero>
```

Lettura con permessi 0400. Con 0 il probe considera assente il controllo di porta. Con 1 o 2 identifica OLD o NEW. Mancanza del dato, enum sconosciuta o incongruenza sospendono l'interpretazione. Nessun valore autorizza azioni. Prima di considerare un'ulteriore osservazione occorrono fonti specifiche su accessibilità, unità e assenza di effetti collaterali. Non provare indirizzi alternativi. Nessun ripristino sul NAS per questa preparazione. Il ritorno sul sorgente consiste nello scartare la copia o applicare il diff inverso e verificare l'impronta H3 originale.
