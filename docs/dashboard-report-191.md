# Rapporto diagnostico locale

Nella proposta 1.91, un amministratore può scegliere **Hardware e ventola → Genera rapporto diagnostico**. L’anteprima mostra il JSON completo e l’età del campione alla generazione. **Scarica JSON** salva la stessa anteprima in `revival-diagnostica.json` sul computer in uso. Il NAS non conserva copie del rapporto. Per condividerlo occorre inviare il file separatamente.

## Contenuto

Il browser proietta sul rapporto soltanto i seguenti valori dell’ultimo campione ricevuto. Le misure mancanti o fuori intervallo vengono omesse. Un campione privo di valori ammessi produce un avviso senza collegamento di download.

| Campo | Valore |
| --- | --- |
| `uptime_min` | Minuti di attività arrotondati |
| `load_1m` | Carico medio a un minuto con due decimali al massimo |
| `ram_total_mib`, `ram_available_mib` | RAM totale e disponibile in MiB, con verifica della coppia |
| `max_sensor_c` | Temperatura più alta fra i sensori validi, in gradi Celsius interi |
| `max_fan_rpm` | Velocità massima fra le ventole misurate, in giri al minuto |
| `storage_protection` | Stato riconosciuto dalla dashboard, fra `normal`, `warning`, `limited`, `paused` e `shutdown` |

Restano esclusi nomi, indirizzi, identificativi, percorsi, messaggi, log, etichette dei sensori e testo libero. Un singolo campione non misura l’occupazione della CPU su un intervallo. Il carico medio conserva l’unità della vista Hardware. Le misure possono comunque rivelare caratteristiche della macchina. Controllare l’anteprima prima della condivisione.

## Implementazione e verifica

`ui/phase4/diagnostic-report.js` viene unito a `observer.js` da `dashboard_assets.py`. Il pulsante compare entrando nella vista con ruolo amministrativo. Il dialogo e il Blob locale nascono su richiesta. Alla chiusura si rimuove il dialogo e si revoca il relativo URL. Anche il cambio di vista e la sospensione della sessione chiudono l’anteprima. La funzione lascia invariata la cadenza ordinaria della telemetria.

Verifica locale su [`experimental/dashboard-191`](https://github.com/LoreXaI/Revival-OS/tree/8b29e065118d6c5cbf47646b90be5228896f5d58) con `build_public` e `Fixture` di `ui/phase4/test-settings.py`. In Firefox con geckodriver e Chromium con Playwright si è confrontato il testo del file scaricato con il contenuto dell’anteprima e il conteggio delle chiamate API prima e dopo l’operazione. Entrambi i confronti sono riusciti. In Chromium si è anche sostituito il campione con dati sintetici contenenti percorsi, indirizzi, stringhe nei campi numerici e valori fuori intervallo. Verificati esclusione, anteprima immutata al cambio del campione, assenza del download senza misure valide, cambio di ruolo e chiusura alla sospensione. Controllo visivo a 1280 e 390 px. Nessun accesso al NAS o misura di costo fisico.

Per il ritorno togliere il modulo dalla concatenazione e rigenerare gli asset. I file già scaricati restano sotto il controllo dell’utente.
