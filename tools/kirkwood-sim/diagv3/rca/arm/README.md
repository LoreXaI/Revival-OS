# DIAG-V3 · g2, dove si è interrotto il recupero?

**Il guest ARM926 Linux 6.12.119 RR ha tentato una lettura da un puntatore CPU non valido in Symbios durante la preparazione di autosense.** La provenienza del valore rimane ignota. La sequenza combinata g2 resta esclusa. Le configurazioni Kirkwood NAPI96 e V3 non includono il driver Symbios. Nessun verdetto sul percorso SATA fisico o sulle garanzie di RR si ricava da questo episodio.

## Perimetro e ricevute

Archivio privato DIAG-V3/C. Nessuna nuova esecuzione del guest. La console originale di `../rr/private/g2/fault0` contiene 4096 byte, SHA256 `80dcae25…`. Finisce a metà della descrizione del registro r7. I valori r0–r10, ip, sp, fp, pc, lr e psr sono già stati stampati. Mancano il seguito del dump, la traccia completa delle chiamate e la ricevuta finale. La quota esaurita sul PC è riportata in `../../rr/README-retry.md`. Il frammento di console non permette di stabilirne il rapporto causale con l’Oops.

`start.json` identifica zImage `db3efcd9…`, anche in `../variants.json`. Il registro grr.log collega questa immagine al vmlinux `6de6dada…`. Il disassemblato è quello del file collegato su disco. La RAM del guest non è disponibile. La ricetta lanciata usa VersatilePB ARM926, 256 MiB, LSI53C895A emulata, nessuna scheda di rete e iniezione di un errore in lettura su disco sintetico. La versione di run.py su 11f62d77d875f4bd9d5f309120771cd2bef9480f coincide con il digest della ricevuta.

## Stato dell’array al limite della registrazione

- md0 RAID1 metadata 1.0, sdb3 e sdc3, inizialmente [UU]. Lo script g2 imposta l’anticipo a zero, verifica la sola lettura e imposta read_region_kb a 4096.
- Il settore fisico 34816 di sdb corrisponde al settore 32768 di md0, con 2048 settori di partizione e offset dati nullo. Un settore vale 512 B. Il kernel registra EIO, ripianificazione e redirect su sdc3. Lo script ristampa parti di dmesg, quindi le occorrenze duplicate non misurano il numero di guasti.
- Dopo REDIRECT-OK lo script riabilita le scritture, disattiva e rimuove sdb3. Si osservano DEGRADED-OK, l’aggiunta di sdd3 e RECOVER-READ. Lo script verifica recover **prima** dell’ultima lettura. Tre confronti da 4096 B producono lo stesso SHA256 `470d1b89…`. Non si conosce il momento esatto in cui è arrivata l’interruzione rispetto alle istruzioni successive.
- Il contesto interrotto è md0_resync, PID 96. L’assenza di RR-RETURN lascia aperti fine sincronizzazione, ritorno dei parametri, check e integrità finale. Il nome del task non prova una chiamata diretta di MD al punto del guasto.

## Cosa identificano PC e LR

`evidence.json` conserva simboli, quattro finestre A32 e righe sorgenti con SHA256. La corrispondenza tra funzioni incorporate e istruzioni deriva da controllo di flusso, ABI e layout. Il vmlinux è privo di DWARF. La catena in result.json è ricostruita, senza inventare frame della pila.

1. In sym_interrupt a 0xc0346790 r8 riceve DSPS, r9 riceve SDID mascherato a quattro bit. I valori 1 e 2 concordano con SIR_BAD_SCSI_STATUS e target 2. La ricerca DSA ha prodotto un CCB. A 0xc0346b04 il ramo verso 0xc0347108 ammette sia CHECK CONDITION 0x02 sia COMMAND TERMINATED 0x22. Il test di HF_SENSE 0x10 è negativo. Il valore di r9 identifica il target, non discrimina i due stati.
2. In sym_hipd.c righe 3030–3126 il gestore sym_sir_bad_scsi_status salva il residuo, prepara IDENTIFY e invoca sym_prepare_nego a riga 3110. Il BL in 0xc034717c precede LR 0xc0347180 e punta a 0xc0344668. Il registro r2 vale 0xd084bba9, ossia CCB + 936 + 1. La preparazione del CDB REQUEST SENSE di questa invocazione e il suo invio avvengono solo dopo il ritorno mancato.
3. Il prologo legge cp->target a +966, r4 vale 2 come SDID. r5 contiene np 0xd0846000, r1 e r7 cp 0xd084b800. r3 vale np + 52 × 2, cioè 0xd0846068. Il vero tp è r3 + 132, cioè 0xd08460ec. La lettura a 0xc0344680 usa r3 + 180, ossia tp + 48, indirizzo del campo starget 0xd084611c. Il valore caricato in r0 è 0x00a30400.
4. PC 0xc0344688 contiene e5d01214, LDRB r1,[r0,#532]. L’accesso di sym_check_goals in sym_hipd.c riga 1354 legge spi_support_wide. starget_data è a +508 e il byte del flag a +24 con maschera 2. L’indirizzo 0x00a30614 concorda esattamente con il fault in lettura e PGD nullo. PAGE_OFFSET è 0xc0000000.

## È un indirizzo DMA?

Non identificabile dalle ricevute. Il campo CPU starget è assegnato da sdev_target in sym_glue.c riga 813 e azzerato a riga 895. L’oggetto SCSI è allocato con kzalloc per 512 + 56 B. Invece l’HCB contiene la tabella dei TCB in memoria coerente DMA. La testata di ciascun TCB occupa i primi 12 B e contiene luntbl_sa e lun0_sa. Il puntatore CPU occupa gli ultimi quattro byte del TCB da 52 B. Il suo byte alto precede target[3]. L’ipotesi di un byte alto azzerato su 0xc0a30400 è aritmeticamente compatibile ma nessun valore anteriore e nessuna scrittura sono attestati.

Il driver conserva CPU e bus separati e traduce usando la base bus del cluster più l’offset interno. Con cluster da 4096 B, le basi di np, tp e cp hanno residui 0, 0xec e 0x800. Il campo starget ha residuo 0x11c. Il residuo di r0 è 0x400. A parità di allineamento della base bus non è l’indirizzo DMA di queste basi o del campo. Altri oggetti restano possibili. Il valore rispetta l’allineamento a 1024 B dei CCB di 1000 B, condizione insufficiente a identificarne uno.

`dma-source.json` e `dma.json` documentano un controllo condizionale. Il driver usa dma_alloc_coherent con GFP_ATOMIC. Nel percorso ARM non coerente senza CMA il pool atomico predefinito occupa 256 KiB contigui, senza override nella ricetta. I valori 0x008c50ff e 0x00a30400 distano 1487617 B e non possono appartenere entrambi allo stesso intervallo bus contiguo di tale ampiezza. Tuttavia 0x008c50ff è già segnalato come DSA invalido nella coda di completamento, eccede di 255 B un allineamento CCB e precede la fase di recupero. Non autorizza a ricavare la base del pool o la DSA dell’interruzione successiva. Lo stesso bad DSA e ABORT compaiono anche in g8 e g5 con RR-RETURN, mentre g6 completa la transizione senza questo errore. Nessuno dei tre ripete la sequenza combinata. Mancano la mappa effettiva bus/CPU e la storia delle scritture del campo. Nessuna attribuzione a emulatore, DMA, MD, selettore o quota.

## Riproduzione

Dalla directory di questo file con D3 esportata (deposito diag-v3/c), con gli originali g2, g5, g6, g8, retry.json e variants.json conservati, è sufficiente il seguente replay.

```sh
(cd "$D3/rca-asm" && sha256sum -c SHA256SUMS)
nice -n 19 python3 -B reduce.py | diff -u "$D3/rca-asm"/result.json -
nice -n 19 python3 -B dma.py | diff -u "$D3/rca-asm"/dma.json -
nice -n 19 python3 -B test_replay.py
```

Per rifare l’estrazione sono necessari gli alberi temporanei attendibili della build originaria sotto T, il compilatore incrociato, gli oggetti H3 NAPI96 e il riferimento Git della ricetta. grr è un overlay parziale. Il file C viene dalla base guest. L’oggetto sym_hipd.o della base e quello grr coincidono byte per byte con la ricompilazione isolata f5d944e4…. La seconda compilazione aggiunge le costanti di layout e la sola maschera support_wide. Le operazioni restano nei temporanei privati di /dev/shm. I due replay del layout hanno prodotto lo stesso JSON.

```sh
nice -n 19 python3 -B evidence.py "$T" | diff -u "$D3/rca-asm"/evidence.json -
nice -n 19 python3 -B dma.py "$T" | diff -u "$D3/rca-asm"/dma-source.json -
nice -n 19 python3 -B layout.py "$T" | diff -u "$D3/rca-asm"/layout.json -
```

La rigenerazione completa richiede la disponibilità degli ingressi di build. Il primo replay non necessita di toolchain, sorgenti temporanei, accesso al banco o nuovo avvio. Il dossier privato non è una proposta di modifica del driver né una qualifica fisica.
