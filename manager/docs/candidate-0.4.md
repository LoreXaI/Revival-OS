# Manager 0.4.1 · anteprima desktop

La 0.4.1 usa il [contratto delle attività](../../docs/contracts/workload-policy.md) della candidata Revival OS 1.91-rc1. Il firmware e il Manager hanno versioni indipendenti. [Scarica installer e manuali](https://github.com/LoreXaI/Revival-OS/releases/tag/manager-v0.4.1).

## Leggere le attività

Registra il TS-419P+ con sistema Revival ed esci da Offline e dal Catalogo di prova. Da **Panoramica**, apri **Attività NAS** per raggiungere la lettura in **Pacchetti**. Confronta l’indirizzo e verifica con una fonte indipendente l’impronta del certificato HTTPS pubblico del NAS. Scegli il PEM, inserisci le credenziali di amministratore e conferma il dispositivo. Premi **Leggi attività NAS**. Il campo del pacchetto può restare vuoto.

Il Manager apre una sessione per una singola lettura e chiede la disconnessione al termine. Mostra l’ora locale della lettura, lo stato dei turni, i motivi di rinvio più comuni, la prossima data utile in UTC e l’ultimo esito verificato quando disponibili. Tale esito può appartenere a un turno precedente. La percentuale del check RAID descrive l’avanzamento. La prova del risultato resta nel registro residente.

Il campione di carico è facoltativo. La sua età è calcolata al momento della lettura, usando i tempi di attività del NAS. Il Manager ignora le misure di un campione futuro o più vecchio di 330 secondi. Mostra la velocità in KiB/s solo quando il registro riporta una verifica RAID in corso e il campione indica la stessa azione. Per aggiornare la fotografia ripeti la lettura. Per i dettagli del turno e la configurazione usa **Manutenzione storage** nella dashboard.

## Verificare un pacchetto

**Invia per verifica** conserva il percorso di verifica del NAS. Con un pacchetto schema 2 il Manager mostra la classe dichiarata per il servizio e l’eventuale classe dello scanner ReadyMedia. Ad esempio, la classe di fondo del solo scanner lascia ordinario il servizio di streaming. Serve una verifica del processo per conoscere la priorità applicata dal kernel.

L’installazione richiede la seconda conferma e una nuova autenticazione. Il Manager confronta nuovamente indirizzo, certificato, impronta del file e dati ricevuti dal NAS, compresa la dichiarazione. Se cambiano, riparti dalla verifica. Prima di tornare al firmware 1.90 controlla la [compatibilità dei pacchetti](../../docs/contracts/workload-policy.md#ritorno-a-190).

## Compatibilità

| Risposta del NAS | Comportamento del Manager |
| --- | --- |
| `GET /api/telemetry?workload=1` riuscito | Mantiene in memoria i soli campi utili al riepilogo. La lettura usa la sessione autenticata già prevista dal client. |
| HTTP 400 sulla richiesta estesa | Ripete una volta il GET base nella stessa sessione per il gateway 1.90. |
| Accesso negato, errore di rete o altro errore HTTP | Termina la lettura. Un errore di autenticazione richiede il controllo di account e permessi. |
| `storage_workload` assente o scaduto | Conserva il riepilogo dei turni. Il carico risulta indisponibile. |
| `declared_work` assente in `inspect` | Mantiene la verifica dei pacchetti precedenti e indica l’assenza di dichiarazione. |
| Dichiarazione presente e incompatibile | Blocca la verifica. Le classi riconosciute sono `ordinary` e `background`. Solo ReadyMedia ammette l’eccezione `scanner`. |

### Novità della 0.4.1

La 0.4.1 mantiene la compatibilità con i NAS che omettono le nuove misure. La pianificazione resta sulla dashboard.

- Un campione scaduto conserva l’età alla lettura. La velocità zero rimane visibile quando misurata. Una ricostruzione e una verifica RAID hanno etichette distinte.
- Il riepilogo riporta anche il motivo generale di un blocco, il numero di dischi che hanno superato il test SMART in corso e la prima data di rivalutazione comunicata dal NAS. Un turno in attesa può riportare un’altra attività in corso. L’orario di rivalutazione non garantisce l’avvio.
- La verifica del pacchetto indica la richiesta firmata e ammessa dal NAS. Il Manager ricontrolla il profilo e la classe prima di installare. Ogni variazione interrompe l’installazione. Il NAS mantiene la responsabilità di autorizzare l’identità e il contenuto. Senza dichiarazione, il pannello ricorda la regola di eredità dello schema 1. La priorità dei singoli processi resta da verificare.
- Il NAS autorizza i profili e le attività. La dashboard e il Manager mostrano in ordine alfabetico le attività restituite da `inspect`, anche per un nuovo profilo. Con una dichiarazione presente controllano gli identificatori di applicazione, profilo e attività (`[a-z][a-z0-9-]{0,31}`), il limite di 4096 byte per la dichiarazione compatta e le classi. Una richiesta che eleva la priorità di un’attività rispetto al servizio interrompe la verifica.

Puoi chiudere il Manager dopo la lettura. Il client non tiene aperto un ciclo di aggiornamento e non invia comandi di pianificazione o arresto. Per tornare alla visualizzazione precedente usa il client pubblicato 0.4.0. Il NAS conserva lo stato dei turni.

## Prove riproducibili

Dalla cartella `manager/` con le dipendenze di sviluppo installate esegui

```sh
python -m pytest -q tests/test_resident.py tests/test_desktop.py
python -m pytest -q
```

Il 19 dicembre 2026 la revisione locale dei client per la candidata 1.91-rc1 ha superato i 55 test di sessione residente e desktop su Ubuntu 26.04, Python 3.12.14 e PySide6 6.12.1. Quattro prove di kit e installazione richiedono archivi esatti o strumenti di rilascio locali. Il server HTTPS simulato registra per una lettura ordinaria solo accesso, GET e disconnessione. Le fixture simulano l’ammissione di un nuovo profilo con due attività. Coprono anche un cambio di profilo durante la conferma, il valore zero, la soglia inclusiva di 330 secondi e il superamento della soglia di una frazione di secondo.

Le prove usano un server HTTPS locale, dati sintetici e Qt fuori schermo in italiano e inglese. Coprono la seconda verifica prima di installare, il rifiuto di dichiarazioni inattese, la lettura sul gateway precedente, la scadenza del campione e la pulizia del riepilogo al cambio di contesto. La [CI del commit c3604a7](https://github.com/LoreXaI/Revival-OS/actions/runs/50402511474) ha superato 198 test su Ubuntu (4 esclusi) e 186 su Windows (16 esclusi). Su Windows ha installato, avviato e disinstallato il programma. Su Ubuntu ha verificato l’applicazione congelata e prodotto il DEB. Il collaudo desktop non copre il ciclo completo di aggiornamento sul NAS fisico.


### Verifica della 0.4.1

Il commit `911185f` ha superato 230 test locali con gli archivi reali. La [CI desktop](https://github.com/LoreXaI/Revival-OS/actions/runs/50408591608) ha superato 226 test su Ubuntu (4 esclusi) e 214 su Windows (16 esclusi). Su Windows ha inoltre verificato installazione per utente, avvio e disinstallazione. Il setup resta privo di firma Authenticode. I due manuali da 12 pagine includono le viste aggiornate di attività e pacchetti.
