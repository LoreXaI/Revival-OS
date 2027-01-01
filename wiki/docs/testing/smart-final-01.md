# SMART-FINAL-01 · Che cosa si può qualificare separatamente?

**Revival 1.91 H3, solo laboratorio.** SMART-CORE funziona senza rete e senza il gestore degli aggiornamenti. Il primo confronto proposto è BUILTIN contro CORE. La p1 attuale di riferimento resta `bfbc1f3f`. Conservare il turno 1/2 e le protezioni della candidata. Il [primo inventario](smart-01.md) documenta la situazione precedente alla convergenza.

| Immagine | SHA-256 abbreviato | Verifica disponibile |
| --- | --- | --- |
| BUILTIN | 2915b321 | Database incorporato, eliminazione della tabella automatica e dell'aggiornatore standard |
| CORE | 8ca95588 | Due composizioni identiche e confronto SMART su ARM926 |
| OPT | 7727e758 | Policy e sensori separati da CORE |
| CORE con ADMIN autonomo | 2e5e9c8c | Composizione isolata da OPT |
| CORE, ADMIN e OPT | 604f3d | Ripristino su p2 sintetica con gpgv |
| Con rinnovo autonomo | a9d72ff4 | Due composizioni identiche e ripristino ARM926 |
| Variante E5 nativa | 95c0f94f | Composizione sperimentale, costo incrementale sul dispositivo da stabilire |

Le immagini sono derivate da p1 mediante installatori e controlli dei singoli file. Non sono firmate per l'installazione. H3, RootFS1 e DTB sono riferimenti invariati. Ogni ritorno simulato ha come obiettivo l'identità di p1. Il guest usa il kernel compatibile ARM926 e risposte SAT sintetiche. Restano da verificare sul Kirkwood i tempi, il consumo e la continuità del servizio.

## Cosa cambia per chi usa il sistema?

La prima acquisizione completa riconosce modello e firmware nella tabella canonica. Il percorso modificato in smartctl riusa il formato delle regole prioritarie e le rivaluta dopo IDENTIFY. Il chiamante non deve indovinare il dispositivo prima di aprirlo. Un cambio di generazione, firmware, regole o una pubblicazione incompleta richiede di ritornare alla selezione canonica. La sonda energetica semplice non apprende un profilo. Le identità dei dischi e le temperature rimangono separate.

Nei 17 confronti sono stati verificati output normalizzato, esito e comandi, inclusi standby, profilo troncato, sostituzione, Samsung e disco sconosciuto. A caldo, 502 compilazioni regex contro 7, sette comandi per entrambi, di cui un READ DATA. Per due ordini contrapposti di otto acquisizioni per gruppo il tempo CPU medio è passato da 120 a 30 ms. Il tempo trascorso medio è passato da 120,625 a 30 ms. I conteggi per riga CPU sono operazioni, tick a 100 Hz, processi creati e due estremi in secondi. Nessuna proiezione diretta sul Feroceon.

Il rinnovo ordinario a 210 s lascia margine rispetto al limite termico di 300 s. Il riuso del campione per la manutenzione ha una finestra distinta di 120 s. Senza campione valido resta il raffreddamento di sicurezza. La durata del firmware è indicativa, l'esito finale richiede verifica del registro. La dashboard mostra lo storico per dispositivo, attesa del secondo membro e campioni scaduti. Non ricostruire lo storico precedente senza identità certa. La pausa rinvia gli avvii. Il test già avviato nel disco prosegue. Verificare la riconciliazione prima del ritorno a versioni che ignorano la pausa. Il conteggio dei dischi riconosciuti rimane indisponibile quando mancano associazioni affidabili.

## Serve aggiornare le chiavi a ogni scadenza?

La variante con rinnovo verifica il certificato nel [programma upstream](https://github.com/smartmontools/smartmontools/blob/main/src/update-smart-drivedb.in) come dati esclusivamente al comando amministrativo. Per la primaria già autorizzata GnuPG 2.4.7 verifica autocertificazioni, capacità, scadenze e revoche presenti. Per una primaria diversa occorre autorizzazione separata. Il [manuale di gpgv](https://www.gnupg.org/documentation/manuals/gnupg26/gpgv.1.html) chiarisce il rapporto di fiducia con il portachiavi. Nella prova storica il certificato scaduto nel 2025 produce anche codice zero e VALIDSIG. Il controllo completo lo rifiuta, ammette il rinnovo al 31 dicembre 2030, respinge un ritorno al vecchio certificato e rileva la revoca sintetica. Nessuna scoperta offline di revoche successive. La persistenza richiede data attendibile e p2 integra.

Su immagini p1 complete il rinnovo costa 831.131 byte con gzip -1 e 777.725 con gzip -9 rispetto alla variante con gpgv. La differenza di spazio libero ext4 è 1.732.608 byte. La variante con gpgv da sola richiede in futuro un certificato distribuito attraverso un canale fidato. Non è stato realizzato un servizio di distribuzione Revival.

### Quanto semplifica un caricamento locale?

La [tabella per smartmontools 7.4](https://raw.githubusercontent.com/smartmontools/smartmontools/refs/heads/drivedb/7.3/smartmontools/drivedb.h) e la [firma distaccata](https://raw.githubusercontent.com/smartmontools/smartmontools/refs/heads/drivedb/7.3/smartmontools/drivedb.h.raw.asc) sono due file. La finestra potrebbe consentire un'unica selezione multipla, riusando l'upload del broker. Servirebbero comunque un'azione autorizzata, la verifica della coppia e la gestione del certificato. Il solo file di testo non dimostra l'origine. L'upload è una possibilità valutata, non implementata. Per minimizzare gli interventi resta disponibile il solo aggiornamento esplicito, senza polling, insieme al database incorporato. Un formato di pacchetto proprio introdurrebbe una responsabilità di pubblicazione.

## Come riprodurre le verifiche?

Consultare [composizione e restituzione ad A e B](https://github.com/LoreXaI/Revival-OS/blob/616782f1/tools/smart-final-01/README.md), [verificatore](https://github.com/LoreXaI/Revival-OS/blob/16e57a2f/buildroot/full-system/smart-admin/README.md) e [replay del simulatore](https://github.com/LoreXaI/Revival-OS/blob/3b6de566/wiki/docs/testing/opt-04.md). Console 2 per i profili, 3 per il ritiro RAM, 4 per gpgv, 5 per il rinnovo e 6 per CORE. I digest consentono di riconciliare gli estratti con il deposito privato. La copertura comprende il rifiuto del campione corrotto, perdita di p2 e ripristino. La prova di rinnovo end-to-end usa trasporto locale su host. Il guest verifica separatamente certificati e ripristino. Non equivale al download amministrativo sul dispositivo.

La prova RAM di CORE copre otto file, veto dei lock, termine regolare, EOF, scadenza e perdita del processo proprietario. Il TTL massimo è 300 s, con tempo di ritiro aggiuntivo. Le immagini con ADMIN richiedono qualifica separata. Prima del banco servono revisione di A e preparazione indipendente del ritorno con B. Il trasferimento dei risultati su main resta subordinato alla decisione di integrazione.

[Qualifica, costi e digest](evidence/smart-final-01/v1/qualification.json) · [Confronti OpenPGP](evidence/smart-final-01/v1/renewal.json) · [Manifesto](evidence/smart-final-01/v1/manifest.json) · [Impronte](evidence/smart-final-01/v1/SHA256SUMS.txt)
