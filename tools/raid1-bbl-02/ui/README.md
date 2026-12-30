# RAID1-BBL-02 · Controlli della dashboard

Dal checkout sperimentale, con Python 3, Firefox e geckodriver disponibili, indicare con OUT una nuova directory per le schermate sintetiche. La prova genera gli asset con `dashboard_assets.build_public`, riusa il server locale e le fixture di BBL-01. Solo loopback.

```sh
nice -n 19 python3 -B tools/raid1-bbl-02/ui/test.py --screenshots "$OUT"
nice -n 19 python3 -B ui/phase4/test-storage-bbl.py
nice -n 19 python3 -B ui/phase4/test-storage-counters.py
nice -n 19 python3 -B tools/raid1-bbl-02/ui/cost.py
```

## Cosa viene provato

- La scheda SMART e la guida non avviano ispezioni o richieste di inventario a riposo. «Aggiorna stato» chiede l'inventario. «Verifica compatibilità» chiede la revisione corrente e un piano esplicito, che può risvegliare i dischi. La presenza di due copie sane non dimostra l'esistenza del registro.
- Sei esiti di disponibilità e rifiuti per revisione scaduta, UUID differente, membro duplicato e scadenza del piano. Su RAID precedente, confronto del codice, conferma del backup, annullamento e un solo invio anche in caso di doppio clic. Un amministratore può ritrovare il lavoro dopo una ricarica. Nella stessa scheda si conserva il solo ID del lavoro in sessionStorage. Con un altro browser usare «Aggiorna stato». Durante il lavoro la vista SMART attiva legge lo stato ogni quattro secondi. Il cambio vista interrompe la lettura, senza annullare il lavoro nel NAS.
- L'esportazione richiede i POST amministrativi di ispezione. La fixture verifica il nome e il contenuto del Blob JSON prima del salvataggio, con due blocchi codificati separatamente. Il file contiene un elenco ordinato `base64`. Ogni blocco va decodificato singolarmente e i byte concatenati in ordine. Il client scarta cambi di ID, numero di parti fuori limite, frammenti corti intermedi, codifica invalida e diniego di accesso. La prova non attesta un archivio reale, il ripristino o la scrittura sul filesystem del browser.
- Lo stato incompleto resta visibile in Gestione RAID. Una creazione conclusa con riserve discordanti mostra l'avviso specifico senza suggerire montaggio o adozione. I controlli amministrativi sono nascosti al ruolo privo di accesso. Le verifiche di autorizzazione effettiva restano al backend.

## Revisione visiva e costo

Con lo stesso campione a 1390 × 975 di finestra, `folded.png` mostra la proposta nel dettaglio chiuso, `untouched.png` quella adottata. La prima lascia più spazio alle baie ma nasconde disponibilità e verifica. Nella seconda la riga indipendente è leggibile sotto la sintesi sanitaria, prima dei comandi dei singoli dischi. Nel dialogo la guida espone significato e limiti. Nella conferma il codice e la casella del backup sono separati dagli avvertimenti. A 390 px i comandi occupano la larghezza utile, la casella resta allineata al testo, il dialogo è scorrevole. In Gestione RAID l'avviso sulla creazione rimane distinto dall'esito dell'operazione. Da verificare su dispositivi tattili reali, lettori di schermo e tema chiaro.

`cost.py` confronta il checkout con `2c7ac27104ec13dcdff196102cd52e9c16ebeee6`. L'incremento è di 3.374 B nella shell HTML, 13.172 B nello script condiviso di Archiviazione, 1.390 B nel relativo CSS e 838 B nel modulo di Gestione RAID. A cache vuota SMART richiede 17.936 B aggiuntivi negli asset già previsti. La colonna gzip stima la sola compressione locale. L'effetto su tempo di risposta e CPU del NAS resta da misurare.
