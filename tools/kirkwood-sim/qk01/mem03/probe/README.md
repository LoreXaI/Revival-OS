# MEM-03 · Profondità della coda XOR/DMA

Prototipo offline per i kernel già costruiti X0D e X1D. La sonda usa un canale DMAengine esclusivo e l'interfaccia del driver esistente. Nessuna installazione o modifica della r5.

## Capacità e vincoli

Nel sorgente 6.12.119 del banco, mv_xor.h riserva nominalmente 3.072 descrittori da 64 B per canale. L'allocazione può fermarsi prima per mancanza di memoria. mv_xor_tx_submit() avvia la prima catena e collega i descrittori successivi. La soglia di avvio è uno. La chiamata issue_pending() a fine ondata non trattiene i descrittori già inviati. Le profondità 1, 2, 4 e 8 sono massimi del produttore software.

La sonda richiede lo stesso driver, dispositivo, canale e capacità di copia e XOR del banco precedente. DMA usa offset 00, scrive una destinazione distinta e legge una o tre sorgenti distinte. Ogni richiesta ha un contesto di callback, cookie e mapping proprio. I segmenti iniziano su linee separate e non vengono riassegnati prima della fine dell'ondata. Gli invii non aggregano le richieste di interrupt. Il campo peak_pending_at_return è il massimo dei descrittori già inviati la cui callback deve ancora arrivare all'uscita da una submit. early_waves conta le ondate nelle quali la callback del primo descrittore precede l'ingresso nell'ultima submit. Questi dati non descrivono direttamente la profondità hardware.

reuse8 conserva otto slot per operando in tutti i bracci, CPU inclusa. A 256 KiB e XOR3 la memoria persistente dei buffer è circa 8,13 MiB. Le singole allocazioni fisicamente contigue possono comunque fallire per frammentazione. La sonda usa allocazioni non bloccanti con limite di 3 MiB arrotondati per operando, 4.096 richieste e 64 MiB logici per comando. L'anello stream rimane fuori dal primo confronto. Per il confronto con QD1 storico servono nuove misure. La v3 cambia da uno a otto slot e mappa l'intera estensione protetta della destinazione.

## Piani

- **Ridotto.** X0D, canale dma0, CPU comune per QD1 e QD2. Copia a 4 KiB come controllo negativo e XOR3 a 4, 16 e 256 KiB. Dodici piloti da otto richieste, poi 36 finestre in tre rotazioni. Ogni braccio occupa una volta ogni posizione nella terna di ciascun carico. Per ogni taglia coincidono byte logici, ripetizioni, controlli, offset e slot.
- **Completo.** 32 piloti su entrambi i canali, poi 200 finestre su CPU e dma0 QD1/2/4/8 con cinque rotazioni. Aggiunge 120 KiB e descrittori più profondi dopo verifica dei piloti. Il piano ridotto viene prima del completo.

Registrare parete monotona, CPU del chiamante, estremi di CPU di sistema, softirq, IRQ XOR e contatori del lavoro concorrente. La contabilità del chiamante ha granularità di 10 ms e da sola non separa il lavoro IRQ e softirq. I tempi da submit a callback di richieste sovrapposte possono sommarsi a più della durata della finestra. Il tempo di attesa del drain va tenuto separato dal costo di verifica completo esterno alla finestra.

Per una verifica successiva di CPU disponibile, appaiare QD1/QD2 per gli stessi byte XOR3 a 16 e 256 KiB, alternare l'ordine e affiancare un produttore breve e verificabile in RAM con quantità di lavoro fissata. Annotare inizio e fine dei due lavori riferiti allo stesso clock monotono. Controllare quota di sovrapposizione e CPU di sistema a parità di lavoro effettivo. Solo dopo un confronto valido, ripetere con la sonda CESA standalone già utilizzata, distinguendo preparazione, trasformazione e verifica. Scartare l'attribuzione alla trasformazione quando l'intervallo concorrente ricade fuori da essa.

## Guardie e chiusura

Per un futuro passaggio fisico, usare il soccorso RAM qualificato con supporti fuori. Confermare l'identità di avvio e artefatti, l'assenza di swap e dispositivi a blocchi, la memoria e temperatura a ogni blocco e la diagnostica contatori spenta durante le misure. Usare soltanto la sonda necessaria alla comparativa. Prima dei piloti confermare almeno 96 MiB disponibili. Richiedere l'esito di tutti i piloti prima della serie. La comparativa si svolge in RAM.

L'attesa delle callback è limitata a 500 ms per ondata. Un errore locale di mapping o preparazione drena le richieste già accettate, poi libera le risorse. Se lo stato della submit o del completamento è indeterminato, la sonda si sigilla e trattiene mapping, callback, buffer e canale. Raccogliere solo lo stato e chiudere quella sessione. Niente retry o rilascio forzato. Su esito sano richiedere uguaglianza fra invii, callback, completamenti e controlli, e fra map e unmap. Sigillare la sonda, ripristinare il flag di mount del procfs, rimuovere i soli file temporanei verificati e fare rientro col percorso già qualificato. Il profilo di banco ha unload disattivato.

## Riproduzione offline

Generare il piano con `python3 -B plan.py --reduced` e un modulo per ciascun albero configurato. Copiare in una directory nuova solo i due ingressi indicati. Gli alberi devono corrispondere al kernel e al suo Module.symvers.

```bash
cp Kbuild xor_lab_v3.c "$NEW/"
make -C "$LINUX" O="$OBJ" ARCH=arm CROSS_COMPILE="$CROSS_COMPILE" M="$NEW" modules
```

Entrambi i moduli ARM X0D e X1D hanno prodotto lo stesso digest. Il controllo separato ARM926 con `REVIVAL_XOR_CPU_FIXTURE` ha superato sei casi negativi, tre CPU e la chiusura. Verificare la console con `python3 -B plan.py --guest "$CONSOLE"`. Questa build di prova rifiuta il DMA.
