# Protezione storage e ammissione delle operazioni

**Revisione 2, ramo sperimentale `experimental/storage-gate-transaction`.** Sul riferimento delle [quattro finaliste](sys-01-finalists.md) proponiamo di conservare la revisione della decisione e rivalidarla nel consumatore. Il valutatore pubblica su RAM senza attendere i lettori. Gli esperimenti di supervisione web hanno una patch e una radice di prova distinte.

## Dalla decisione al servizio

Il formato di `gate` v1 resta invariato. Il file aggiuntivo `gate-proof` contiene una riga canonica `v1 REV INO STAMP P I M C S LP LI LM LC LS`. La richiesta di valutazione e la decisione visibile sono distinte. Per REV si usa l'identificativo monotono della richiesta **effettivamente pubblicata**. La coda lo ricava da CLOCK_BOOTTIME in ns, avanzando rispetto agli identificativi già assegnati. INO e STAMP identificano il file e il tempo del gate. Per ciascuno dei cinque bit resta l'ultima REV pubblicata che ha imposto il blocco, anche dopo la rotazione delle 32 ricevute. Una rivalutazione degli stessi dati con un'altra richiesta riceve un nuovo identificativo. Il completamento del medesimo commit interrotto mantiene la revisione originale.

Il valutatore conserva i lock esistenti. Dopo aver preparato il nuovo inode e la storia con predecessore e prova, pubblica gate, storia e prova in ordine, quindi toglie la richiesta dalla coda. Durante la transizione `pending` impedisce l'ammissione. Il recupero dopo il cambio del gate controlla la proposta e termina i passaggi mancanti senza ringiovanire il campione. Una proposta superata non sostituisce la decisione pubblicata. Quando la coda satura, resta il veto di overflow. Un blocco pubblicato fra due stati normali rimane rilevabile. Un passaggio fugace di pending o overflow o una valutazione superata possono invece sfuggire ai due estremi.

Il permesso iniziale vive nel processo per la sola operazione e nello stesso avvio. Il lettore verifica directory, tipo, proprietario, modalità e numero di link, controlla contenuto, inode, corrispondenza delle viste ed età massima di 330 s. Una revisione diversa alla seconda lettura blocca anche a bit uguali. Gli identificativi appartengono alla politica del sistema nel boot corrente. Cambiare disco non trasferisce il permesso, riavviare elimina le prove volatili. Si richiede una radice runtime fidata e un unico produttore del protocollo.

| Consumatore | Ultimo controllo e limite |
| --- | --- |
| rTorrent | Rivalidazione prima dell'invio dei comandi di caricamento e avvio. Ripristino del vincolo di sessione solo con mancato invio certo. Una sequenza di RPC può aver già prodotto effetti. |
| aMule | Nuovi download, risultati di ricerca e riprese singole o multiple, inclusa la ripetizione del trasferimento dopo autenticazione. Restano disponibili le operazioni di arresto. |
| Avvio P2P, indicizzazione e servizi multimediali | Gli script ricontrollano prima della consegna. Arresto intenzionale e sospensione per protezione restano distinti. |
| Manutenzione SMART e RAID | Controllo all'ammissione e vincoli di manutenzione e recupero preesistenti. Una richiesta al kernel già accettata segue le regole del sottosistema. |
| Termica e spegnimento | Politiche di isteresi, scadenza, conferma e arresto restano al valutatore. Nessun lock di un consumatore protegge la durata di un lavoro. |
| Notifiche e ripresa | I vincoli di sospensione guidano le azioni successive. Un arresto dopo commit può perdere una notifica. Il recapito esattamente una volta resta fuori garanzia. |

**La rivalidazione restringe la finestra, senza offrire ammissione atomica presso un altro processo.** Prima della comparsa di pending il vecchio permesso è ancora visibile. Dopo il controllo finale il valutatore può bloccare prima dell'invio, dell'avvio o della sospensione effettiva. Un servizio già in esecuzione richiede una sua azione di revoca. Nessuna deroga ai veti SD1, incluso il cambio inode. Nessuna riammissione di finestre escluse.

## Attesa limitata con P1 e P3

**Resta il veto su `PENDING`.** Il marcatore segnala una decisione ancora aperta. Nel [lotto F1111 con SD1](https://github.com/LoreXaI/Revival-OS/blob/40022f4a7c46651cd7fa89a326b4558187349da4/wiki/docs/testing/eth06.md#f1111-con-sd1-su-h3) compare durante il controllo. Le misure non identificano né il richiedente né la durata. Il protocollo transazionale dei profili P1 e P3 permette di riconoscere i blocchi pubblicati nel frattempo, con i limiti seguenti.

Abbiamo accodato la stessa rivalutazione ordinaria, con campione valido e decisione iniziale normale. I lettori C e shell hanno rifiutato il permesso finché la coda era presente. La prova tiene traccia anche delle transizioni che un consumatore fermo in attesa può perdere. Le cinque sequenze restituiscono lo stesso risultato su host e QEMU user ARM926, con BusyBox sul sistema ospitante.

| Durante l'attesa simulata | Decisione finale | Classi con blocco pubblicato dopo la revisione iniziale |
| --- | --- | --- |
| Nessuna variazione | Normale | Nessuna |
| Volume indisponibile alla valutazione | Blocco | P2P, indicizzazione, manutenzione |
| Volume scomparso e tornato prima della valutazione | Normale | Nessuna |
| Blocco pubblicato e successivo rientro dopo isteresi | Normale | P2P, indicizzazione, manutenzione |
| Coda piena, ingresso respinto, svuotamento e nuovo campione valido | Normale | Nessuna |

Nel terzo caso il valutatore non vede l'indisponibilità. Nell'ultimo caso il trentatreesimo ingresso genera davvero overflow. Dopo lo svuotamento il veto persiste fino al campione valido. Al risveglio il consumatore non può dedurre dai cinque marcatori che nel frattempo c'è stato overflow. Le prove impongono un ordine di eventi, senza stimare la probabilità che ricadano in una particolare scadenza fisica.

Un'eventuale attesa dovrebbe sospendere le nuove autorizzazioni e scartare il vecchio permesso. Servirebbero continuità verificabile sugli eventi di veto, compreso overflow, confronto delle cinque revisioni nello stesso avvio e rivalidazione completa entro il termine originario. Alla scadenza, in caso di dubbio o di blocco intermedio si interrompe. Una lettura finale valida non dimostra che un'operazione già ammessa si sia fermata durante l'attesa. Il banco conserva lo STOP immediato. Nessun nuovo ciclo di polling, nessun cambio al firmware.

[Cinque sequenze](evidence/storage-gate/pending-v1/pending.json) · [Metodo e sorgenti](evidence/storage-gate/pending-v1/manifest.json) · [Impronte](evidence/storage-gate/pending-v1/SHA256SUMS.txt)

## Priorità del valutatore

Sul singolo core host abbiamo ritardato, sospeso e terminato i lettori. Con 25 ms di ritardo imposto, le mediane di attesa alla prima presa del valutatore nei nove casi per cella sono espresse in ms.

| Strategia | Lavoro intermedio | Dopo la presa o punto equivalente | In lettura |
| --- | ---: | ---: | ---: |
| Revisioni senza lock del lettore | 0,00141 | 0,00142 | 0,00123 |
| Lock condiviso | 25,250 | 25,240 | 25,242 |
| Lock sul solo controllo finale | 0,00144 | 25,254 | 25,241 |

Due lettori successivi sono entrati anche con il valutatore già in attesa, portando il ritardo a circa 81 ms con entrambe le forme di lock. La prova finita mostra un rinvio prolungabile. Scegliamo i marcatori per non far dipendere la tempestività della protezione da un processo sospeso. Nel caso inverso, con il valutatore già nel lock prima di pending, i lettori con lock rifiutano e quelli con marcatori possono ancora vedere la decisione precedente.

## Prove offline e ritorno

In due avvii ARM926 abbiamo interrotto preparazione, salvataggio, pubblicazione del gate, storia, prova e rimozione dalla coda. La ripresa ripetuta conserva la decisione. La suite comprende anche sostituzioni di identità, coda satura, rotazione, corruzioni e 18 rivalidazioni ritardate. A parità di fixture, 64 misure per variante con storia piena danno 39,80 → 48,84 ms CPU media per valutazione, 40,15 → 49,21 ms di durata mediana, 700 → 712 KiB di RSS massimo e 5.617 → 7.629 byte di storia. Il caso esteso ha raggiunto 15.598 byte. Il +22,7% CPU riguarda il singolo valutatore del guest. La frequenza e il costo sul NAS restano da misurare.

| Radice ext4 | Variazione su P0 b9f89c0c | Prova rescue ARM926 |
| --- | --- | --- |
| P1 e5aeb5d7 | Solo storage | Aggiornamento e ritorno riusciti |
| P2 8ab7e83f | Solo supervisione web C a eventi | Aggiornamento e ritorno riusciti |
| P3 7105abaa | Unione disgiunta P1 e P2 | Aggiornamento e ritorno riusciti |

Le repliche hanno digest identico. Il recupero ha preservato p2 e GPT e superato la preparazione SWUpdate e la verifica Samba autenticata nel guest. I pacchetti sono copie sperimentali con fiducia di laboratorio. Il cambio di versione richiede coda scarica, operazioni concluse e scarto dei permessi. Una transazione incompleta richiede il produttore compatibile. Le prove dei client usano sostituti del trasporto e, per alcune dipendenze, header di sviluppo host con librerie ARM. Prima di una release servono SDK definitivo e prova dei demoni reali. Il confronto F1111 sulla P0 ha precedenza su questi profili. Discovery e supervisione generale restano fuori dalle immagini.

[Prove di recupero](evidence/storage-gate/v2/guest.json) · [Contesa](evidence/storage-gate/v2/strategies.json) · [Regressioni e rollback](evidence/storage-gate/v2/replay.json) · [Distinte delle immagini](evidence/storage-gate/v2/profiles.json) · [Fonti e riproduzione](evidence/storage-gate/v2/manifest.json) · [Impronte](evidence/storage-gate/v2/SHA256SUMS.txt)

## Archivio della prima revisione

La sezione seguente descrive il prototipo 058a4df, limitato al valutatore prima dell'estensione ai consumatori.

**Prototipo sperimentale sul ramo `experimental/storage-gate-transaction`.** La base è la [revisione delle finaliste](sys-01-finalists.md) `ab2001cc`. Nessun nuovo processo residente. La correzione è circoscritta al valutatore. La p1 della candidata, i lettori installati e le previsioni congiunte restano invariati.

## Quale decisione sopravvive?

Una generazione può produrre un blocco anche se il valore dell'ingresso e il secondo di uptime coincidono con quelli della lettura precedente. Nella versione di partenza, se fallisce la sostituzione di `history` dopo la comparsa del nuovo `gate`, il recupero può rivalutare lo stesso ingresso quando il volume è tornato disponibile. La cronologia finale può così perdere il blocco pubblicato.

Il prototipo conserva l'ordine della [coda esistente](sys-01-functional.md) e i suoi lock. Prima della pubblicazione salva in RAM il nuovo inode in `gate.next` e la storia proposta in `history.prepared`. Questa identifica richiesta completa, predecessore, ricevuta, inode e contenuto del gate. Con `pending` ancora presente sostituisce prima `gate`, poi `history`. Solo allora il campo `gate_published` della ricevuta descrive una pubblicazione effettiva. Ogni sostituzione è atomica sullo stesso filesystem. Il protocollo rende recuperabile la sequenza di due sostituzioni.

| Ultimo punto raggiunto | Cosa fa il successivo drain |
|---|---|
| Solo gate temporaneo | Scarta la bozza non pubblicata e rivaluta la richiesta rimasta in coda. |
| Cronologia preparata, gate temporaneo | Conserva l'isteresi e la decisione come non pubblicata. Richiede un nuovo campione, anche già accodato. In sua assenza mantiene un veto tramite overflow. |
| Gate pubblicato | Verifica identità e byte del gate, richiesta, predecessore, cronologia e stato. Completa la registrazione senza ricalcolare la decisione o aggiornarne l'ora. |
| Cronologia pubblicata | Verifica la ricevuta e completa la rimozione dalla coda. Una seconda esecuzione non duplica la decisione. |
| Coda svuotata | Non ripete il lavoro. Per gli stati discordanti verificati durante il recupero mantiene il veto. |

Il caso critico riprodotto passa da permesso a blocco, poi a pausa delle acquisizioni. Il blocco intermedio compare nella cronologia anche a parità di timestamp. Il primo campione sano avvia i 30 secondi di isteresi. A 29 secondi la pausa resta attiva, a 30 termina. Il disarmo durante il recupero continua a impedire lo spegnimento. Le prove usano prenotazioni sintetiche senza azionare l'alimentazione.

## Che cosa vede un lettore?

Il formato pubblico del gate rimane v1. Un consumatore che trova `pending` o `overflow` si ferma. Una lettura già iniziata in shell o nel codice C di ammissione può ancora restituire il permesso letto prima del blocco. Nella sovrapposizione forzata il lettore diagnostico SD1 rileva il cambio d'inode anche dopo due pubblicazioni e lo svuotamento della coda. **Resta il veto su GATE_INODE e INPUT_INODE.** La coda conserva 32 ricevute e non certifica l'assenza di tutti i transitori. Non viene introdotto alcun nuovo tentativo automatico.

La garanzia riguarda la fine inattesa del processo a parità di avvio, su `/run` fidato. Non copre un riavvio, la perdita del filesystem, il recapito delle notifiche, la pubblicazione simultanea delle viste accessorie o l'intervallo tra il controllo del consumatore e l'azione. Il ritorno alla versione precedente è provato a coda scarica con transazione completata. Per il recupero di una transazione in corso serve il valutatore nuovo.

## Prove offline e costo

Le stesse **38 prove** passano su host e su QEMU user ARM926. Comprendono il controesempio originale, la migrazione, il recupero interrotto più volte, i guasti ai rename, i file discordanti, le collisioni di contenuto, le letture sovrapposte e le scadenze. Altre sette prove per architettura coprono disarmo, saturazione, risincronizzazione e dimensioni. Il caso con quattro dischi, sette stati di capacità aggiuntivi, due testi da 2.047 byte e 32 ricevute occupa 15.348 byte su ARM. La lettura ammette fino a 32.768 byte. Un superamento in preparazione ferma la pubblicazione e conserva la coda.

Due avvii di sistema QEMU ARM926 hanno verificato interruzioni dopo staging, preparazione, pubblicazione del gate, pubblicazione dello storico e rimozione dalla coda. In ciascun caso il valutatore ordinario ha eseguito il recupero due volte e il lettore BusyBox ARM ha controllato blocco e successiva riapertura. La prova preliminare aveva lasciato la macchina virtuale in arresto dopo i controlli. I due avvii sotto riportati terminano automaticamente con riavvio richiesto e chiusura dell'emulatore.

| Misura a cronologia piena | Base | Prototipo | Differenza |
|---|---:|---:|---:|
| CPU media per valutazione | 39,798 ms | 48,018 ms | +8,220 ms |
| Durata mediana incluso lancio | 40,172 ms | 48,394 ms | +8,222 ms |
| Picco RSS | 700 KiB | 716 KiB | +16 KiB |
| Dimensione finale di history | 5.617 B | 7.507 B | +1.890 B |

Sono 64 valutazioni per variante, dopo il riempimento, a ordine alternato e invertito tra avvii. Nel guest il sovraccosto CPU del singolo valutatore è del 20,65%. I tempi usano il calendario virtuale di QEMU. Non stimano la CPU fisica o il picco di spazio complessivo di tmpfs.

**Proposta.** Conservare il prototipo separato. Recupera la storia delle decisioni pubblicate con due nomi temporanei e senza un nuovo demone. Prima di un'eventuale integrazione vanno valutati il costo sul dispositivo e il contratto dei lettori già in corso. Né questo collaudo né lo storico da solo autorizzano una deroga al veto diagnostico.

[Prove di compatibilità e interruzione](evidence/storage-gate/v1/replay.json) · [Misure dei due avvii](evidence/storage-gate/v1/guest.json) · [Manifesto e metodo](evidence/storage-gate/v1/manifest.json) · [Impronte](evidence/storage-gate/v1/SHA256SUMS.txt)
