# SYS-01 · Consegna dei campioni e protezione storage

**Verdetto del 21 dicembre 2026.** La correzione [5585262](https://github.com/LoreXaI/Revival-OS/commit/55852628240498bb089bc457690c47de76a49423) supera i casi funzionali riprodotti su host e due avvii QK-01 ARM926 isolati. Resta sperimentale, su base 1.91 r5 `cf20505`. Sul NAS non è stata dimostrata una perdita delle protezioni. Servono ancora prove sul prodotto integrato e il turno coordinato con B.

Nella base, due chiamate con esito zero potevano indicare una valutazione eseguita oppure un lock indisponibile. La [ricerca sulla sincronizzazione](https://github.com/LoreXaI/Revival-OS/blob/004e57e/wiki/docs/testing/sys-01.md) resta separata. Il produttore unico e le ottimizzazioni dei servizi non fanno parte di questa correzione.

## Prova decisiva

Una prova host sospende il proprietario del lock dopo il calcolo e prima della pubblicazione. Nel frattempo arrivano altri due campioni. Al rilascio del proprietario, la coda si svuota senza una nuova chiamata. In QK-01 la stessa sequenza usa un lock indipendente e il recupero esplicito, con uptime sintetico. Le due repliche concordano.

| Secondo sintetico | Temperatura | Valutazione conservata | Decisione applicabile |
|---|---:|---|---|
| 100 | 60 °C | Primo rilievo caldo | Superato |
| 160 | 60 °C | Conferma critica, `last_confirmed` | Superata prima della pubblicazione operativa |
| 161 | 28 °C | Ultimo dato, pausa prudenziale | Nessuno spegnimento autorizzato |

In un **episodio distinto** il dato resta caldo. Sullo stesso identificativo, il lock RAID occupato restituisce 75 e lascia intatta la prenotazione. Liberato il lock, la conversione atomica della prenotazione in tentativo riesce. Il duplicato viene rifiutato. Le tre asserzioni e gli ID si trovano in [checks.json](evidence/sys-01-functional/v1/checks.json). Nessun comando di alimentazione è stato impartito al NAS o al PIC.

## Contratto operativo

| Esito del comando | Interpretazione |
|---|---|
| 0 | Operazione richiesta riuscita. Per `drain` la coda può già essere vuota. La prova della singola valutazione è la ricevuta con ID. |
| 75 | Contesa. Prima del campionamento manca un nuovo dato. Se il proprietario del valutatore è occupato dopo la consegna, la generazione resta in RAM. |
| 76 | Arresto o sospensione. Nella ricevuta di capacità indica anche una misura storica differita. |
| 77 | Coda piena al nuovo `submit`. Campione respinto esplicitamente e autorizzazioni sospese fino a un nuovo campione ammesso. |
| 1 o 2 | Errore, richiesta non più autorizzabile oppure argomenti non validi. |

- Cron e termica conservano le cadenze, le soglie SMART e la politica di standby. Il tentativo fermato prima dell'acquisizione lascia l'ultimo motivo per sorgente in `last-skip-*`. Il ciclo successivo può riprovare. Non si forza un risveglio.
- Il campionatore rilascia il lock RAID e passa il dato completo al valutatore. Prima di pubblicare `protection-input`, il valutatore ammette una copia nella coda in RAM. Il lock del campionatore viene rilasciato prima del calcolo. L'uscita a coda vuota e la consegna successiva sono serializzate.
- Solo la generazione corrente può pubblicare i nuovi permessi operativi. `history` conserva le ultime 32 ricevute, l'ID valutato, l'ultima criticità, l'ultima conferma e l'eventuale ultimo input scaduto. `status.json` espone l'ID operativo. Il timestamp della misura SMART resta distinto da generazione e ora della valutazione.
- Il supervisore in modalità normale riprende il lavoro interrotto al controllo periodico, con pausa ordinaria di 15 s dopo il lavoro. Il recupero non interroga nuovamente SMART. L'eventuale misura di capacità sul volume richiede un lock RAID condiviso non bloccante. Il rinvio è distinto dalla valutazione termica.
- Il rinnovo della stessa conferma non estende i 30 s di autorizzazione. La verifica finale confronta episodio, prenotazione, policy, identità del disco, freschezza, transizioni e coda. La prenotazione diventa tentativo solo a verifica positiva. Una volta consumato, il tentativo non si ripete automaticamente durante lo stesso episodio.
- La presenza di `pending` o `overflow` sospende le nuove acquisizioni previste dai controlli comuni a rTorrent e aMule. La ripresa dei servizi, la manutenzione e il recupero RAID conservano controlli dedicati.

## Prove e limiti

I [due](evidence/sys-01-functional/v1/guest-1.json) [avvii](evidence/sys-01-functional/v1/guest-2.json) mostrano anche il percorso ordinario. La termica e il campionatore consegnano due generazioni con il valutatore occupato. Il supervisore ne conferma entrambe in ordine. Un successivo campionamento e una richiesta di capacità portano a quattro ricevute. La sequenza critica utilizza una radice sintetica separata nello stesso guest.

Su host, 12 casi con ASan e UBSan includono arresto del proprietario, sostituzione del disco, cambio policy, sospensione amministrativa, coda satura, errore di pubblicazione e recupero dopo la ricevuta. I sette casi senza barriera sono ripetuti sugli eseguibili ordinari host e ARM in emulazione utente. Le 39 osservazioni SMART e termiche di confronto coincidono con la base. I controlli delle acquisizioni sono provati in C, C++ e BusyBox. Il test di spegnimento usa sostituti dei servizi e del PIC. La verifica di avvio controlla il nuovo digest del supervisore.

Il giornale è volatile e limitato a 32 richieste. La garanzia riguarda le generazioni ammesse nello stesso avvio. Un campionamento impedito, un errore prima dell'ammissione, una coda piena o la perdita della RAM richiedono un riscontro distinto. I file sono sostituiti singolarmente. La ricevuta arriva dopo le pubblicazioni richieste. Una notifica esterna inviata dopo la ricevuta non dispone di conferma di consegna.

Prima di proporre l'integrazione occorre verificare immagine e pacchetti completi, transizioni reali, ripresa dopo contesa, notifiche e comportamento delle applicazioni. Il turno fisico richiede un piano coordinato con B. Nessun incentivo termico o spegnimento reale è previsto da queste fixture.

**Guardiano del banco.** In parallelo B ha verificato 12 esiti locali di guasto e funzionamento e due serie da 9 casi sul trasporto simulato. Ogni serie ha ammesso due finestre e respinto le altre sette. L'equivalenza su SSH, la rimozione dei processi remoti e il profilo reale restano da qualificare. Le misure prestazionali ETH-06 restano sospese.

## Riproduzione

Usare la [procedura della revisione](https://github.com/LoreXaI/Revival-OS/blob/55852628240498bb089bc457690c47de76a49423/buildroot/full-system/storage-protection/QUALIFICATION.md), il [manifesto](evidence/sys-01-functional/v1/manifest.json) e le [impronte](evidence/sys-01-functional/v1/SHA256SUMS.txt). Il controllo degli estratti pubblici non richiede la root privata. Il replay integrale richiede gli originali di laboratorio. Nessun dato di questo lotto aggiorna i coefficienti del simulatore.
