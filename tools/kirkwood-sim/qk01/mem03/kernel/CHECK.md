# MEM-03 · quanto costa attendere il check P?

Proposta per TS-419P+, Linux 6.12.119 X1D. **Solo progetto**, separato dalla [patch biofill](README.md). H3 r5 non abilita Async TX DMA. Nessuna modifica al RAID1 in esercizio.

## Evidenza e domanda

Nel RAID5 temporaneo della campagna XOR fisica 01, tre membri da 4 MiB, X1D ha registrato 2.097 invii e completamenti XOR multisorgente, 8.589.312 B di risultato. X0D ne ha registrati zero. Il totale del passaggio non isola i soli check P.

Nel sorgente X1D, `drivers/md/raid5.c` 2211–2250 e 2275–2344 esegue `ops_run_check_p` sotto `local_lock` per CPU. `drivers/dma/mv_xor.c` 1441–1444 offre XOR senza XOR_VAL. Il ripiego di `crypto/async_tx/async_xor.c` 368–384 può inviare XOR al DMA, attendere attivamente e verificare gli zeri con `memchr_inv`. Il polling può raccogliere completamenti (`mv_xor.c` 714–729). Misurare prima iterazioni e durata per check, separando tempo trascorso da CPU effettiva. Se il margine è trascurabile, fermarsi.

## Variante da progettare

1. Solo check esplicito RAID5 sano (`MD_RECOVERY_CHECK`), senza reshape, 4 KiB, motore verificato. Opzione spenta di default. Invariati riparazione, rebuild, RAID6, scritture, XOR_VAL nativo e limiti MD. La soglia r5 di profondità 4 non garantisce quattro DMA in volo.
2. Prendere il riferimento allo stripe prima di `async_xor_offs`, con `ASYNC_TX_ACK | ASYNC_TX_XOR_DROP_DST`, parità come prima sorgente e destinazione. Il ripiego CPU può eseguire la callback in linea. Un ritorno NULL non richiede una seconda XOR. Non conservare gli array per CPU.
3. `mv_xor.c` 222–239 rilascia il riferimento DMA prima della callback sotto lock. Esiste anche il riferimento del mittente (`include/linux/dmaengine.h` 630–640, `async_xor.c` 207–225). Riaccodare lo stripe una sola volta dopo **ritorno dall'invio e callback**, verificando ultimo unmap e visibilità su ARM non coerente. Niente attese o scansione sotto lock. Il worker MD verifica la pagina all'offset corretto e pubblica `zero_sum_result`. Preservare gestione dei guasti, mismatch e divieto di riparare in check (`raid5.c` 4300–4389).
4. Il polling ha limiti distinti di 5 s per invio e completamento (`drivers/dma/dmaengine.c` 526–544, 1568–1586), con errore fatale in `async_tx_quiesce`. Non rinviare la scansione senza vigilanza equivalente per IRQ perso, errore, stop e callback tardiva. Mai riusare pagine ancora accessibili dal motore o terminare un canale condiviso.

## Prova discriminante

Offline verificare ordine degli eventi, fallback, doppia notifica e arresti. Introdurre un mismatch noto su fixture sacrificabile, controllando settori segnalati e digest invariati. QEMU non prova la coerenza DMA.

Sul silicio confrontare X0D, X1D originale e variante spenta/accesa in ordine bilanciato. Stessi settori e domanda SMB/NFS, anche controllo senza servizi. Separare sonde e run puliti. Registrare IRQ, completamenti, attese, coda, CPU sistema, progressi MD e applicativi a scadenza comune, tempo finale e p95/p99 dei servizi. Arrestare su errori o stallo. Scartare vantaggi dovuti a meno manutenzione. Nessun fit storico.

## Contratto eseguibile

Da qk01, `python3 -B -m mem03.lifetime` esplora gli ordini di pubblicazione per un singolo stripe. Il modello richiede il rilascio del mittente e quello del descrittore prima della lettura nel worker. Fra 18 combinazioni regolari (incluse parità integra e discrepanza) sei consentono la callback prima dell'ultimo rilascio. Sono ordini possibili, senza frequenza assegnata. Si provano anche 36 interposizioni di stop. In caso di stop prima della pubblicazione il riferimento resta trattenuto in attesa di recupero controllato. La suite respinge la doppia notifica e impedisce la lettura se manca uno dei due eventi.

Questo modello verifica solo il protocollo proposto. Restano da implementare e provare sincronizzazione e barriere ARM, identità della generazione, uscita da timeout e rilascio finale dopo stop. La serializzazione effettiva del kernel può escludere alcuni ordini. Non introdurre il percorso nel firmware finché questi vincoli rimangono aperti.

## Esito dello studio dei completamenti

**Proposta sospesa.** Leggere il [confronto sorgenti](COMPLETIONS.md) e la [verifica storica](HISTORY.md). Le delimitazioni fisiche di B isolano 1.024 completamenti multisorgente nel periodo del check X1D, senza attribuzione per stripe. La [prova di ordinamento](../LIFETIME.md) inizia dopo l'ammissione. In do_async_xor, async_xor.c 64–80, un errore persistente di preparazione può ripetere il tentativo prima del ritorno. Un watchdog avviato soltanto a invio terminato non copre questa fase. Prima di proporre codice occorrerebbe anche dimostrare un'ammissione limitata, senza terminare il canale condiviso.

Evitare di impostare semplicemente cb_fn in async_xor_val_offs. Il ripiego passa il controllo ad async_xor_offs e chiama nuovamente l'epilogo dopo la scansione. Occorre un solo proprietario della pubblicazione, anche se la XOR termina in linea. Nessun cambiamento a DMA_XOR_VAL, DMA_PREP_INTERRUPT o ai registri. La verifica dello zero resta individuale.
