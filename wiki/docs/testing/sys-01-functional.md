# SYS-01 · Consegna dei campioni e protezione storage

**Questo ramo conserva la variante [SATA-02](#sata-02-risveglio-dopo-risposta-ata-incerta).** La verifica sul NAS documenta esclusivamente la [base integrata](https://github.com/LoreXaI/Revival-OS/blob/e7fc907e0dbbcfcca27256e5a6f19b7016e2a3ad/wiki/docs/testing/sys-01-functional.md). Per il prototipo valgono le prove in QK-01 e il replay della politica termica.

**Aggiornamento del 21 dicembre 2026.** La [revisione operativa](#revisione-operativa-della-policy) supera il collaudo di laboratorio e la [verifica sul NAS](#verifica-sul-nas). La base è 1.91 r5 `cf20505`. La prima revisione [5585262](https://github.com/LoreXaI/Revival-OS/commit/55852628240498bb089bc457690c47de76a49423) rimane documentata per rendere verificabile la differenza. Sul NAS non è stata dimostrata una perdita delle protezioni.

Nella base, due chiamate con esito zero potevano indicare una valutazione eseguita oppure un lock indisponibile. La [ricerca sulla sincronizzazione](https://github.com/LoreXaI/Revival-OS/blob/004e57e/wiki/docs/testing/sys-01.md) resta separata. Il produttore unico e le ottimizzazioni dei servizi non fanno parte di questa correzione.

## Revisione operativa della policy

**Correzione funzionale verificata.** La revisione [e08fad1](https://github.com/LoreXaI/Revival-OS/commit/e08fad155df79cfed2047ac12942c120c614b9e2) è stata installata sul TS-419P+. Mantiene i servizi, Samba e i parametri termici della base. Include solo la correzione funzionale dello storage. La p1 precedente con SHA-256 iniziale `6a9f0aad` resta il riferimento di ritorno.

### Cosa succede se l'operatore disarma mentre si valuta un allarme?

Nel caso riprodotto il valutatore leggeva la policy prima di aspettare il lock di consegna. Con il disarmo durante l'attesa pubblicava ancora una richiesta di spegnimento. La verifica finale respingeva l'autorizzazione. Il test non ha provocato spegnimenti. Ora il configuratore prende lo stesso lock durante la sostituzione del file, lo rilascia prima della rivalutazione e il valutatore controlla la policy nella sezione protetta. Se il configuratore incontra contesa restituisce 75 e mantiene il valore salvato. Se il valutatore trova una modifica incompatibile con la decisione conserva il lavoro e impedisce l'autorizzazione.

La [riproduzione della corsa](evidence/sys-01-functional/v2/handoff.json) include la verifica con BusyBox ARM in modalità utente su kernel host. Una seconda apertura trova il lock occupato prima e dopo la sostituzione, libero prima della rivalutazione. Lo stato e il richiamo finale sono sostituiti nel test del configuratore.

### Campione, generazione e decisione

Il [replay del campionatore](evidence/sys-01-functional/v2/sampler.json) usa due dischi sintetici. Le generazioni a 100, 160, 161 e 190 s riportano campioni SMART rispettivamente di 100, 160, 160 e 190 s. A 161 s la temperatura alta è ancora quella della lettura precedente. La terza ricevuta non costituisce una terza osservazione fisica. La generazione finale più fredda toglie l'autorizzazione e conserva la traccia della criticità. La ripresa dopo contesa non interroga nuovamente SMART. Cambiando le identità sintetiche dei dischi, le quattro decisioni non riutilizzano i vecchi membri.

I salti prima dell'acquisizione rimangono distinti dalle generazioni ammesse alla coda. Il recupero non può ricostruire un dato mai campionato. Un codice 75 richiede quindi il controllo dello stadio e della ricevuta. Il test sintetico di ingresso diretto nel valutatore usa una sequenza termica diversa dal replay del campionatore.

### Immagine e rientro

La [ricevuta del soccorso ARM926](evidence/sys-01-functional/v2/firmware.json) attesta due immagini identiche, nove sostituzioni su 1.372 file e collegamenti e la transizione fra le radici con impronte iniziali `6a9f0aad` e `f84e7320`. In entrambi i versi il soccorso ha verificato preparazione, autenticazione, installazione e ripristino con due riletture della p1, p2 e GPT invariate. Chiavi esclusivamente del guest. La prova non attesta l'avvio ordinario su H3. Per il ritorno si conserva la p1 originale, poiché una ricompilazione di controllo del vecchio valutatore ha prodotto un digest diverso pur mantenendo la stessa ABI.

Due avvii funzionali separati usano i nove file estratti dall'immagine finale e riletti nel guest di laboratorio prima del lancio. La [prima ricevuta](evidence/sys-01-functional/v2/guest-1.json) e la [seconda](evidence/sys-01-functional/v2/guest-2.json) coprono contesa, recupero, conservazione dell'episodio critico e autorizzazione singola su albero sintetico. La prova dei dodici profili di supervisione aggiunge marcatori al campionatore e resta distinta.

Per riprodurre le verifiche usare la [procedura aggiornata](https://github.com/LoreXaI/Revival-OS/blob/c56ce02bf3543f259184c3702c038b07fec0fa07/buildroot/full-system/storage-protection/QUALIFICATION.md), il [manifesto v2](evidence/sys-01-functional/v2/manifest.json) e le [impronte v2](evidence/sys-01-functional/v2/SHA256SUMS.txt). La proposta di integrazione è limitata a questo componente dopo avvio, transizioni, servizi e ritorno verificati sul dispositivo da B.

## Prima revisione e prova decisiva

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

## Verifica sul NAS

B ha installato la sola correzione funzionale sulla base H3 con Samba S1. Dopo il riavvio ordinario ha verificato l’intera p1 `f84e7320`, i nove file modificati, l’identità del kernel e della GPT, l’avvio dei servizi e il RAID1 integro a riposo. Il montaggio automatico NFS sul client è tornato in attesa. La [lettura successiva all’avvio](evidence/sys-01-functional/h3-v1/postflight.json) riporta una generazione corrente, configurazione concorde, due dischi e nessuna richiesta pendente o eccedente la coda. La pubblicazione aveva 18 s, gli attributi SMART 51 s su entrambi i dischi in rotazione, il controllo termico 2 s e il PIC 3 s. [Manifesto del turno](evidence/sys-01-functional/h3-v1/manifest.json) e [impronte](evidence/sys-01-functional/h3-v1/SHA256SUMS.txt).

La verifica fisica copre l’aggiornamento e lo stato ordinario in un istante. Le prove con contesa forzata, allarmi sintetici, autorizzazione finale e ripristino della p1 riguardano il laboratorio. Nessun guasto è stato indotto sul NAS. La [quiete con il solo fix](https://github.com/LoreXaI/Revival-OS/blob/38a592bcf9a2a603e1003da78fc4f098714ddd51/wiki/docs/testing/eth06.md#quiete-fisica-del-solo-fix-e-costo-delle-chiamate) è stata rilevata su un avvio diverso da quello storico. La prima misura sotto carico è esclusa. Resta aperto il confronto dei costi a parità di controlli.

**Guardiano del banco nella prima revisione.** In parallelo B ha verificato 12 esiti locali di guasto e funzionamento e due serie da 9 casi sul trasporto simulato. Ogni serie ha ammesso due finestre e respinto le altre sette. La successiva [prova su H3](https://github.com/LoreXaI/Revival-OS/blob/38a592bcf9a2a603e1003da78fc4f098714ddd51/wiki/docs/testing/eth06.md#guardiano-c-su-h3-e-finestra-sotto-carico) ha verificato il ciclo SSH e la pulizia senza GET. Nel GET sono mancati i campioni finali. Le [decisioni prestazionali ETH-06](https://github.com/LoreXaI/Revival-OS/blob/38a592bcf9a2a603e1003da78fc4f098714ddd51/wiki/docs/testing/eth06-coverage.md#prossime-decisioni) restano sospese.

## Riproduzione

Usare la [procedura della revisione](https://github.com/LoreXaI/Revival-OS/blob/55852628240498bb089bc457690c47de76a49423/buildroot/full-system/storage-protection/QUALIFICATION.md), il [manifesto](evidence/sys-01-functional/v1/manifest.json) e le [impronte](evidence/sys-01-functional/v1/SHA256SUMS.txt). Il controllo degli estratti pubblici non richiede la root privata. Il replay integrale richiede gli originali di laboratorio. Nessun dato di questo lotto aggiorna i coefficienti del simulatore.

## SATA-02 · risveglio dopo risposta ATA incerta

**Variante sperimentale separata, verificata fuori dal NAS.** Il [cambiamento autonomo](https://github.com/LoreXaI/Revival-OS/commit/ad9b35ca15aa83a06bddc760051f25710c950b8d) parte da `e7fc907`. Il firmware in servizio resta quello della verifica precedente. Il confronto delle due sequenze fisiche e le varianti con diversa visibilità dei contatori sono nel [dossier del simulatore](https://github.com/LoreXaI/Revival-OS/blob/38a592bcf9a2a603e1003da78fc4f098714ddd51/wiki/docs/testing/eth06.md#risveglio-attraverso-uno-stato-ata-incerto).

Dopo una risposta incerta il campionatore mantiene `unknown` nel quadro corrente. Il file facoltativo `confirmed-N` in RAM memorizza l'ultima risposta certa e l'uptime del ciclo che l'ha acquisita. La lettura avviene sotto lo stesso lock del campionatore. Deve corrispondere al ruolo, alla generazione del disco, alla chiave di identità e al record energetico precedente. In assenza di identità persistente resta il vincolo al diskseq del boot corrente. Se il record manca o non supera i controlli, la sonda prosegue senza recuperare la transizione.

Un nuovo esito positivo `spinning` può recuperare un solo risveglio da `standby` entro 75 secondi inclusi. È una scelta sperimentale basata sull'orizzonte già usato per l'attività RAID. La soglia vale solo per il recupero attraverso `unknown`. Una nuova risposta incerta o il riuso della cache non rinnovano la data. Il recupero conserva i vincoli del timer, del nuovo tentativo dopo 30 secondi e delle prenotazioni di manutenzione. Se questi impediscono la lettura SMART, rimane la pianificazione ordinaria. Il dato storico da solo non fornisce mai una temperatura alla protezione.

La regressione BusyBox si esegue con `python3 -B buildroot/full-system/test-storage-health.py`. Copre ricambio del disco, memoria assente o danneggiata, sospensione, limite 75/76 s, manutenzione, ritorno in standby e una seconda interrogazione inconclusiva dopo un risveglio. In QK-01 il caso corrispondente alle letture H3 conserva gli stessi tempi SMART. Se i contatori aumentano già durante la risposta incerta, la nuova conferma può invece anticipare la lettura. La causa della risposta ATA originaria resta da rilevare in un turno già previsto.
