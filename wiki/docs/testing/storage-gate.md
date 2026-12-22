# Protezione storage dopo un'interruzione del valutatore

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
