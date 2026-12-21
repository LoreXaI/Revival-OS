# MEM-03 · quando si può riutilizzare una pagina?

**Solo dopo la scansione MD della sua stripe** nel contratto proposto. Il credito di invio può invece tornare prima, se sono disponibili altre pagine. [Protocollo](NOTIFY.md) per check P esplicito RAID5 sano a tre membri, senza reshape. Base `5080b9590319f558428997870a2006a5eb4aa51c`, protocollo `e47833134e170857601854a961806a3727b9a208`. Nessun cambiamento a kernel o coefficienti.

## Prova di ordinamento

[Estensione](multi_lifetime.py) di [lifetime](lifetime.py). Ogni stripe ha ID, offset logico allineato, inizio e fine in passi logici, risultato P di 4096 B, evento terminale e coppia slot/generazione. Si riserva una pagina alla consegna del lavoro. Un rifiuto per coda piena precede ogni mutazione. Le generazioni sono interi senza limite nel modello.

1. Un canale FIFO completa i descrittori. La raccolta sotto lock, da IRQ o polling esplicito, consegna una callback per descrittore. Due completamenti possono condividere una notifica. Il ripiego CPU in linea non ha descrittore e precede il ritorno.
2. Ritorno del mittente e callback rilasciano riferimenti distinti. Serve inoltre la pubblicazione esplicita di visibilità dopo l'ultimo rilascio. Il worker non scansiona sotto lock. Ogni residuo è confrontato separatamente con zero. Due errori identici producono due mismatch distinti.
3. Il worker può già essere attivo. Prima di dormire ricontrolla atomicamente la coda. A budget esaurito può cedere e riprendere senza nuovo risveglio. Il modello limita il numero di scansioni per turno. I tempi CPU del turno e i costi della notifica competono al calendario prestazionale.
4. La scadenza parte dal primo pronto. Senza restituzione anticipata, Q=1/2 e B=4/8 richiedono un drenaggio parziale. Con Q=1, B=8, otto slot, reinvio dopo visibilità e limite di tre scansioni, il test raggiunge otto pronti con un solo DMA pendente al massimo. Un risveglio, turni 3+3+2. La coda finale di tre si svuota alla scadenza anche senza segnale di fine.
5. Il watchdog per stripe è separato dalla scadenza di raccolta. Un IRQ perso può essere recuperato dal polling prima del limite. Timeout, errore DMA o stop fermano gli invii e trattengono tutte le pagine vive, anche dopo callback tardiva. Nessun recupero automatico o pubblicazione di successo dopo il guasto. Gli esiti già pubblicati restano validi.

## Riproduzione

Dalla directory `tools/kirkwood-sim/qk01` eseguire

```sh
python3 -B -m mem03.multi_lifetime
python3 -B -m unittest mem03.test_multi_lifetime test_mem03
```

Per due richieste ammesse, 447 ordini compatibili con i vincoli FIFO e con callback in linea o DMA. Quattro esecuzioni per ordine (B=1/2, worker attivo o inattivo) danno **1.788 drenaggi**. Per B=2 si inserisce uno stop a ogni confine in entrambi gli stati del worker. **7.546 arresti**, 12.578 pagine trattenute sommate fra esperimenti indipendenti. Ogni traccia locale viene verificata con `lifetime.exercise`. [Tredici test dedicati](test_multi_lifetime.py) e undici regressioni iniziali superati, inclusi 258 generazioni consecutive dello stesso slot con rifiuto dei token obsoleti.

L'enumerazione copre le transizioni dichiarate dopo l'ammissione. Non dimostra barriere ARM, coerenza DMA, liveness con scheduler ostile, gestione di un contatore finito né ripristino del canale. Avanzamento del tempo, dispatch e visibilità sono eventi espliciti. Le interazioni reali di [check P](kernel/CHECK.md) richiedono verifica di unmap, timeout, ripristino e quiescenza prima di qualsiasi riuso dopo errore. Nessuna conclusione prestazionale o ammissione di Q=4/8.
