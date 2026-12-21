# ETH-06 F2.1 · Letture di tempo e saturazione di ETH-T0 v4

La fixture verifica il conteggio dei campioni selezionati, persi e saltati, la conservazione dei delta nulli e il passaggio attraverso i limiti a 32 bit. Replica offline sintetica su host e ARM926, con digest identico sui dati grezzi. I tempi inseriti sono deterministici. Nessuna stima della latenza fisica, nessuna taratura.

## Replica

Preparare percorsi assoluti ed esportati come per la prova ARM di t0. FIXTURE è la radice di t0, TREE la sorgente Linux 6.12.119 originale, HISTORIC la radice della revisione 389ded37b221669903200be7f369efce8482325c con il decoder eth-t0. CCARM indica il compilatore incrociato ARMv5TE soft-float con libc statica e QEMU l'eseguibile qemu-arm. Usare Python 3.10 o successivo e GCC host con ASan e UBSan in una copia scrivibile.

```sh
sha256sum -c SHA256SUMS
python3 -B replay.py >new.json
cmp new.json result.json
```

Le impronte dei sorgenti richiesti sono in replay.py. Si riusano dalla patch v4 la struttura delle banche, il controllo e il formato di esportazione, il wrapper del poll e il ritorno immediato per budget zero con OOM. Il corpo ridotto esercita solo questa uscita. Il primo tentativo di estrazione del ramo includeva righe successive per un return presente nel contesto della patch. Il confine corretto è la chiusura del blocco di diagnostica, con restituzione di zero. Si iniettano due ingressi IRQ, uno per porta, per ogni poll della porta primaria. Il test copre anche il passaggio per zero dei contatori IRQ cumulativi e controlla i delta modulo 2³². Non autorizza finestre con 2³² osservazioni.

Il replay estrae clocksource_mmio_readl_down da drivers/clocksource/mmio.c e simula il registro discendente di timer-orion.c. L'estensione a 64 bit somma differenze modulo 2³² con aggiornamenti intermedi espliciti, verificati contro un riferimento assoluto. Tale estensione appartiene alla fixture. La frequenza convenzionale produce 5 ns per tick. Un intero giro fra due sole letture dà lo stesso valore grezzo, quindi il test richiede aggiornamenti distanti meno di un giro. La prova copre fino a cinque passaggi per lo zero. I controlli non eseguono il timekeeper Linux né le letture MMIO di Kirkwood.

## Risultati

Ogni cattura produce due banche, anche con zero poll. Il decoder originale verifica le pagine e la contabilità. Cinque alterazioni vengono respinte, per conteggio perso, valore fuori intervallo, ritorno anticipato, timestamp incoerente e pagina ripetuta. Il digest in result.json copre lo stream completo prima della riduzione. Per ogni riga vale seen = saved + lost + skipped.

| Poll | Passo | Salvati | Persi per saturazione | Saltati per passo |
| ---: | ---: | ---: | ---: | ---: |
| 0 | 1 | 0 | 0 | 0 |
| 255 | 1 | 255 | 0 | 0 |
| 256 | 1 | 256 | 0 | 0 |
| 257 | 1 | 256 | 1 | 0 |
| 1027 | 3 | 256 | 87 | 684 |
| 1027 | 5 | 206 | 0 | 821 |
| 1027 | 4294967295 | 1 | 0 | 1026 |

Sul solo ramo provato il contatore verifica cinque letture di tempo per record salvato e zero per ogni poll saltato o perso. La coppia finale è successiva al timestamp di ritorno interno. I delta imposti ripetono 0, 5, 10, 5 e 65 ns. Al passo 5 tutti i 206 delta risultano nulli per allineamento con la sequenza, anche senza perdite. Il valore modale e i quantili dei campioni possono quindi dipendere dal passo. Sul dispositivo servono clock attivo e frequenza verificati, prova di monotonicità per oltre due giri, osservazioni a passi diversi, quota di zeri, minimo positivo e quantili delle coppie, controllo A/A e confronto a domanda fissa con la raccolta spenta. Non sottrarre la coppia come costo dello strumento. Poll, IRQ, maschere, trasferimenti DMA e contesa non sono riprodotti in tempo reale.
