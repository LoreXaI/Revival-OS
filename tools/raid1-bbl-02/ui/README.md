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

## Sessione persa fra dashboard e gestore

Un utente ordinario può esercitare il percorso del browser sul PC. Servono Linux, il compilatore C, OpenSSL, libjansson.so.4 e gli header Jansson. Indicare in `HEADERS` la cartella che contiene `jansson.h` e `jansson_config.h`. Il percorso temporaneo deve essere scrivibile, privato e abbastanza corto per il socket Unix. Il primo comando usa un gestore simulato. Il secondo chiude la connessione HTTP prima di consegnare il primo byte della risposta 202.

```sh
K=tools/raid1-bbl-02
nice -n 19 python3 -B "$K/ui/chain.py" "$HEADERS"
nice -n 19 python3 -B "$K/ui/chain.py" "$HEADERS" --drop
```

Per collegare il gestore ARM usare gli ingressi del [ciclo amministrativo](../README.md#ciclo-amministrativo) e una destinazione `OUT` privata nuova. Usare esclusivamente le due immagini sintetiche `exact` da 68 MiB. Il launcher copia gli intervalli allocati, avvia ARM926 senza scheda di rete e conserva le copie di lavoro. Evitare di pubblicare console, immagini e log del browser.

```sh
nice -n 19 python3 -B "$K/ui/chain.py" "$HEADERS" --drop \
    --guest "$LAB" "$V" "$B/candidate.ext4" "$OUT" "$MD/exact" "$P/extra" \
    >"$OUT.log" 2>&1
python3 -B "$K/ui/review.py" "$OUT" >"$OUT.json"
```

Il nome di uscita deve essere senza estensione. Per la verifica ordinaria omettere `--drop`. Il test riusa la preparazione e il rilascio del caso `clean` di `job.sh`. Le API di inventario, piano e conferma passano da Firefox al server HTTP locale. Il server verifica l'origine locale e la traduce in una coppia HTTPS di prova. Compila `management-cgi.c` e `admin-broker.c` per il PC e usa un vero socket Unix a pacchetti. Il broker ricostruisce per ogni richiesta una sessione sintetica. I controlli di ruolo, identità e scadenza usano le funzioni di `web-session.c`, con pubblicazione e profilo utente simulati. Il test intercetta l'esecuzione di BusyBox, verifica gli argomenti e inoltra solo `status`, `plan` e `commit` sulla seriale di QEMU. Il gestore nel guest usa l'ammissione sintetica e i servizi simulati del ciclo amministrativo.

Controlli e risultati da distinguere

- Senza cookie il CGI risponde 403. Ruolo insufficiente e sessione scaduta danno 401 nel broker. Anche origine, marcatore e tipo del contenuto sono controllati prima di raggiungere il gestore.
- Una scadenza alla prima conferma blocca la modifica. Dopo il nuovo accesso l'operatore richiede un altro piano e conferma con un doppio clic. Il test conta una sola chiamata JavaScript alla conferma.
- Se il 202 si perde, Firefox può ripresentare il POST. Sul percorso HTTP locale è avvenuto con lo stesso corpo e il gestore ha risposto 409 per il blocco già occupato. Si ammette anche un browser che non ripresenta il POST. Deve esserci un solo lavoro accettato. La dashboard indica l'esito da verificare e impedisce di preparare un altro piano finché non viene aggiornato lo stato.
- Una nuova scadenza durante la lettura dello stato elimina l'ID dalla scheda. Dopo l'accesso, «Aggiorna stato» ritrova il lavoro nel gestore. La prova verifica lo stesso ID fino a `prepared`, il volume montato in sola lettura, UUID e membri invariati, il digest del file sul volume prima e dopo, array inattivo senza degrado e disponibilità del comando di esportazione.

Il test non esercita TLS, Lighttpd, l'autenticazione di utenti reali, il timeout effettivo di BusyBox o il download dall'immagine ospite. Il comportamento di ritrasmissione può dipendere dal browser e dal trasporto. Le durate del guest non stimano quelle del NAS.
