# Progettare e valutare una vista di Revival OS

La console deve far riconoscere il NAS e ciò che contiene. Chi la usa dovrebbe distinguere al primo sguardo lo stato dei dati, il destinatario dell’azione e il prossimo passo. Preferire un linguaggio visivo riconoscibile anche togliendo il logo. Conservare permessi, dati, percorsi e prestazioni. Cambiare liberamente una soluzione visiva datata entro il mandato ricevuto.

Questa procedura integra [design](design.md) e [piano di collaudo](dashboard-plan.md#criteri-di-chiusura). Si applica anche in un clone privo di skill locali. Una richiesta di sola critica termina con il giudizio. Una correzione puntuale richiede il confronto mirato sul difetto. Per una nuova vista o una modifica sostanziale della composizione seguire il ciclo completo.

## Prima di disegnare

Aprire nel browser la versione di partenza e percorrere il compito. Annotare ruolo, viewport, stato dei dati, oggetto selezionato e punto d’arrivo. Registrare ciò che si nota per primo e ciò che costringe a cercare. In un incarico esteso, elencare tutte le viste e le varianti coinvolte. Riutilizzare le fixture di [ui/phase4](../ui/phase4/) e gli strumenti del [piano](dashboard-plan.md). Tenere private le catture del NAS.

Scrivere una frase di direzione visiva. Per esempio, nella panoramica dei dischi il frontale scuro deve emergere su un fondo tranquillo, il colore del disco deve guidare verso il suo stato e l’occhio deve arrivare naturalmente al comando pertinente. Valutare pesi, proporzioni, luce, ritmo degli spazi e qualità di icone e illustrazioni nella pagina intera.

## Fedeltà al modello fornito

Distinguere un riferimento grafico richiesto, una dimostrazione di interazione e un esempio da cui trarre ispirazione. Un file può avere più ruoli. Quando l’utente chiede di riprendere la grafica, il modello guida anche proporzioni, carattere, gerarchia e finitura. Lo stile preesistente può cambiare. Separare i dati inventati e i controlli dimostrativi dal codice di produzione.

1. Renderizzare originale e integrazione nello stesso stato a parità di viewport, tema e zoom. Confrontare prima l’intera finestra, poi la superficie utile a parità di larghezza per distinguere l’effetto della navigazione laterale. Segnalare le differenze di scenario.
2. Affiancare le immagini. A dimensione ridotta verificare dove cade lo sguardo. A scala naturale controllare pesi, etichette, stati, proporzioni dell’oggetto, allineamenti ottici, spazio negativo, densità dei comandi e distribuzione dei vuoti. Scorrere e interagire anche su telefono. Un confronto pixel per pixel può aiutare a localizzare una differenza.
3. Per ogni scostamento rilevante indicare l’effetto, la ragione concreta e la correzione. Correggere e ricatturare se si perde gerarchia o leggibilità senza un beneficio dimostrato. Dove un dato manca, riprendere l’intento visivo con informazioni verificate. Dichiarare apertamente gli scostamenti rimasti.

### Esempio pratico con la terza unità

Nel modello Revival Baie, scenario RAID1 con un disco nuovo, confrontare con il caso `disco-nuovo-1280` di [test-storage-bays.py](../ui/phase4/test-storage-bays.py). Il modello esterno resta materiale dell’utente. Gli esempi qui descritti sono criteri per valutare la candidata.

| Osservazione | Decisione da verificare nella resa |
| --- | --- |
| Nel modello lo chassis domina la coppia frontale e dettaglio. Anche a parità di superficie utile, su telefono la versione integrata schiaccia le maniglie e riduce i numeri. | Ripartire la larghezza fra oggetto e dettaglio. Controllare profondità delle maniglie, spie, display e numeri. Conservare sigle leggibili e collegamenti visivi fra membri. |
| Il modello distingue «Non assegnato» dal buono stato del disco. «Nessun RAID rilevato» in verde rischia di sembrare una conferma di disponibilità. | Separare salute, appartenenza e idoneità. Mostrare «Non assegnato» solo quando provato. Un disco senza RAID può contenere dati. |
| Il modello dà rilievo a un comando e spiega l’effetto sul RAID esistente. Una fila di pulsanti compete per lo spazio. | Rendere evidente l’azione consentita, mantenere vicini i dettagli e portare le opzioni occasionali in un menu con etichetta. Citare effetti garantiti dal piano. |
| Il modello presenta il volume come riga azionabile. Una cornice dentro un secondo pannello può nascondere la possibilità di aprirla. | Rendere visibile il percorso verso il volume anche senza hover e indicare quale selezione cambia al clic. |

## Repertorio per compito

Aprire i riferimenti pertinenti e guardare la soluzione concreta. Per un ridisegno cercare anche esempi contemporanei adeguati al problema quando consentito. Registrare quale idea adottare e quale scartare. Questi sono candidati di studio. Solo l’utente può indicare che un esempio è approvato. Non importare asset o dipendenze dei prodotti osservati.

| Domanda | Riferimento da esaminare | Traduzione per Revival |
| --- | --- | --- |
| Quale disco richiede attenzione? | [Synology Storage Manager](https://kb.synology.com/en-global/DSM/tutorial/Quick_Start_Storage_Manager_admin) | Dallo stato d’insieme al componente. Evitare pagine quasi identiche. |
| Quali dischi formano il volume? | [TrueNAS Storage](https://cdn.truenas.com/docs/scale/25.10/scaleuireference/storage/) | Rendere visibili i legami. Usare i concetti MD e le partizioni reali del NAS. |
| Come si riconoscono i collegamenti? | [Topologia UniFi, p. 12](https://dl.ui.com/datasheets/unifi/UniFi_AC_APs_DS.pdf#page=12) | Studiare la leggibilità dei collegamenti fra dispositivi. Disegnare solo relazioni attestate. |
| Come distinguere selezione e apertura? | [Finder](https://support.apple.com/guide/mac-help/organize-your-files-in-the-finder-mchle9f0a1b2/mac) | Provare elenco, icone o dettaglio laterale a seconda delle informazioni da confrontare. |
| Dove mettere le azioni occasionali? | [Menu contestuale di Linear](https://linear.app/changelog/2019-10-07-contextual-command-menu) | Mostrare comandi legati alla selezione e accessibili anche da touch e tastiera. |
| Come raggruppare servizi e dispositivi? | [Sezioni di Home Assistant](https://www.home-assistant.io/dashboards/sections/) | Raggruppare per decisione e variare il peso delle sezioni. Evitare di dare la stessa importanza a ogni valore. |

Come base locale osservare [frontale](../wiki/docs/testing/evidence/dashboard/baie-v2/sata-1280.png), [SMART](../wiki/docs/testing/evidence/dashboard/baie-v2/smart-1280.png), [gestione](../wiki/docs/testing/evidence/dashboard/baie-v2/gestione-1280.png), [telefono](../wiki/docs/testing/evidence/dashboard/baie-v2/volumi-320.png) ed [Esplora file](../wiki/docs/testing/evidence/dashboard/baie-v2/file.png). Sono fotografie della versione 4ea6c1b, aperte alla critica.

## Confrontare, scegliere e correggere

Per cambi sostanziali renderizzare almeno due soluzioni diverse per organizzazione, interazione o priorità. Usare lo stesso compito e gli stessi dati. Cambiare solo colori o raggi degli angoli non costituisce un’alternativa. Con un modello vincolante esplorare solo le decisioni aperte, per esempio due adattamenti al menu laterale. Conservare la versione di partenza come confronto. Una soluzione esistente può concorrere se è realmente praticabile.

Per entrambe le alternative eseguire il compito normale e uno stato difficile pertinente, come un nome lungo, un disco assente o una ricerca interrotta. Verificare anche la resa con dati realistici e incompleti. Annotare cosa convince e cosa si perde per ciascuna soluzione. Catturare anche il momento prima dell’azione. Se il compito è confrontare file, usare nomi simili, date e dimensioni differenti. Una selezione già attiva può nascondere la difficoltà di trovarla. Se il confronto rivela un compromesso evitabile, provare una terza soluzione e ricontrollarla nello stesso scenario.

| Lettura | Domanda per la scelta |
| --- | --- |
| Impatto | Cosa si vede per primo? L’elemento dominante merita lo spazio che occupa? |
| Composizione | La vista è riconoscibile, equilibrata e leggibile anche con molti dati e su telefono? |
| Interazione | Si distinguono oggetto selezionato, apertura, azione primaria e annullamento? Dove serve un tentativo? |
| Stato critico | Si capisce cosa è successo, cosa resta disponibile e come procedere senza rischi? |
| Costo | Quale lavoro avviene nel browser e quale nel NAS? Confrontare richieste, byte, timer e sonde a parità di percorso. |

Chiedere una lettura indipendente a uno specialista autorizzato fornendo compito, schermate senza preferenze dichiarate e vincoli effettivi. Se la delega non è disponibile, eseguire una seconda lettura separata e dichiararla come autoverifica. Selezionare la proposta motivando anche cosa si perde. Applicarla con HTML semantico, CSS, JS ed eventuale SVG locale. Salvaguardare CSP, caricamento differito, permessi, conferme e budget. Non aggiungere polling per la resa grafica.

Rileggere le parole nella vista. Preferire «Esamina disco» a «Ispeziona firme» quando il dettaglio spiega le firme. Un requisito di alternativa testuale può diventare una vista elenco con dati reali. Evitare di copiare il linguaggio della specifica nei pulsanti. Verificare l’azione effettiva associata a ogni verbo.

Dopo la correzione riaprire la vista, ripetere il percorso e confrontare lo stesso stato. Chiudere il giudizio estetico separatamente da funzionalità, accessibilità e prestazioni. Un test superato non compensa un comando invisibile o una composizione confusa. Nel resoconto riportare per vista le prove prima e dopo, le alternative, il giudizio con il suo autore, gli scostamenti dal modello, le correzioni e i limiti. Distinguere le pagine riviste singolarmente da quelle che ereditano solo regole condivise.
